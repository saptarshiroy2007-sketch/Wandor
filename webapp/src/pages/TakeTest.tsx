import { useEffect, useRef, useState } from 'react';
import LoadingScreen from '../components/LoadingScreen';
import { Link, useParams } from 'react-router-dom';
import { Capacitor } from '@capacitor/core';
import { startTestAttempt, submitTestAttempt, flagAttempt, resolveApiUrl, AttemptPayload, McqQuestion } from '../api/client';
import { LockTask } from '../plugins/lockTask';
import { errText } from '../lib/errors';

/**
 * Handles both test types. For 'document' type, this is the screen that triggers
 * the native lock (via LockTask plugin) and listens for leave-attempt events,
 * forwarding each one to the backend flag endpoint. For 'mcq' it's a normal form.
 *
 * No Layout wrapper — spec: full-bleed, no nav, just the question/OMR/progress.
 *
 * Robustness notes (2026-11-01 review):
 * - The countdown is derived from a DEADLINE timestamp, not a chain of 1 s timeouts, so it stays
 *   right when the tab/phone is throttled or asleep (the server still enforces the real limit).
 * - MCQ answers are mirrored to sessionStorage so a refresh or webview reload doesn't lose them.
 * - Leave-attempt flags that fail to reach the server (offline) are queued and retried.
 */
const answersKey = (attemptId: string) => `wandor_answers_${attemptId}`;

const OPTIONS = ['a', 'b', 'c', 'd'] as const;
const optionText = (q: McqQuestion, opt: (typeof OPTIONS)[number]) =>
  ({ a: q.option_a, b: q.option_b, c: q.option_c, d: q.option_d })[opt];

/**
 * When a signed paper link stops working. Local links carry `exp=<unix seconds>`; Supabase/S3 links carry
 * `X-Amz-Date` + `X-Amz-Expires`. Returns epoch ms, or null if the link says nothing (then we fall back to a timer).
 */
function linkExpiry(url: string): number | null {
  try {
    const q = new URL(url, window.location.origin).searchParams;
    const exp = Number(q.get('exp'));
    if (exp > 0) return exp * 1000;
    const d = q.get('X-Amz-Date'); // 20261107T101500Z
    const ttl = Number(q.get('X-Amz-Expires'));
    if (d && ttl > 0) {
      const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z$/.exec(d);
      if (m) return Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]) + ttl * 1000;
    }
  } catch { /* not a URL we can read */ }
  return null;
}
const REFRESH_BEFORE_MS = 5 * 60 * 1000;   // get a fresh link this long before the old one stops working
const FALLBACK_REFRESH_MS = 45 * 60 * 1000; // link carries no expiry: refresh on this cycle

export default function TakeTest() {
  const { testId } = useParams();
  const [attempt, setAttempt] = useState<AttemptPayload | null>(null);
  const [flagCount, setFlagCount] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [submitted, setSubmitted] = useState<{ score: number | null; total: number | null } | null>(null);
  const [loadError, setLoadError] = useState('');
  const [submitError, setSubmitError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);
  const submittingRef = useRef(false);
  const deadlineRef = useRef<number | null>(null);
  const lastAutoSubmit = useRef(0);
  const pendingFlags = useRef<{ attemptId: string; eventType: string }[]>([]);
  const answersRef = useRef(answers);
  answersRef.current = answers;
  const isNative = Capacitor.isNativePlatform();
  // The paper's link expires (1 hour by default) but a locked test can run longer, and an iframe cannot tell us
  // when its page died. So the link is renewed BEFORE it expires, and the student can also reload it by hand.
  const [docUrl, setDocUrl] = useState('');
  const [docKey, setDocKey] = useState(0);        // bump to make the iframe load again
  const [docRefreshing, setDocRefreshing] = useState(false);
  const [docRefreshFailed, setDocRefreshFailed] = useState(false);
  const attemptIdRef = useRef<string | null>(null);

  useEffect(() => {
    startTestAttempt(testId!)
      .then((a) => {
        setAttempt(a);
        attemptIdRef.current = a.attempt_id;
        if (a.type === 'document') setDocUrl(a.document_url ?? '');
        if (typeof a.seconds_left === 'number') {
          deadlineRef.current = Date.now() + a.seconds_left * 1000;
          setSecondsLeft(a.seconds_left);
        }
        try {
          const saved = sessionStorage.getItem(answersKey(a.attempt_id));
          if (saved) setAnswers(JSON.parse(saved));
        } catch { /* storage unavailable or corrupt: start empty */ }
      })
      .catch((err) => setLoadError(errText(err, 'Could not open this test.')));
  }, [testId]);

  // Keep answers across a reload.
  useEffect(() => {
    if (!attempt || submitted) return;
    try { sessionStorage.setItem(answersKey(attempt.attempt_id), JSON.stringify(answers)); } catch { /* ignore */ }
  }, [answers, attempt, submitted]);

  // Fetch a fresh signed link. Starting an attempt that is already open RESUMES it (same attempt, same clock),
  // so this never restarts the timer. If the server hands back a different attempt, ignore it.
  async function refreshPaper(): Promise<boolean> {
    if (!testId) return false;
    setDocRefreshing(true);
    try {
      const a = await startTestAttempt(testId);
      if (a.type !== 'document' || !a.document_url || a.attempt_id !== attemptIdRef.current) throw new Error('not the same attempt');
      setDocUrl(a.document_url);
      setDocKey((k) => k + 1);
      setDocRefreshFailed(false);
      return true;
    } catch {
      setDocRefreshFailed(true); // keep showing the old link; the student can try again
      return false;
    } finally {
      setDocRefreshing(false);
    }
  }
  const refreshPaperRef = useRef(refreshPaper);
  refreshPaperRef.current = refreshPaper;

  // Renew the link a few minutes before it expires, and again whenever the student comes back to this tab/app.
  useEffect(() => {
    if (!docUrl || submitted) return;
    const expiry = linkExpiry(docUrl);
    const wait = expiry ? Math.max(30_000, expiry - Date.now() - REFRESH_BEFORE_MS) : FALLBACK_REFRESH_MS;
    const timer = window.setTimeout(() => { void refreshPaperRef.current(); }, wait);
    const onVisible = () => {
      if (document.visibilityState !== 'visible') return;
      const exp = linkExpiry(docUrl);
      if (exp && exp - Date.now() < REFRESH_BEFORE_MS) void refreshPaperRef.current();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => { window.clearTimeout(timer); document.removeEventListener('visibilitychange', onVisible); };
  }, [docUrl, submitted]);

  // Countdown from the deadline; auto-submits at zero.
  useEffect(() => {
    if (deadlineRef.current === null || submitted) return;
    const tick = () => {
      const left = Math.max(0, Math.ceil((deadlineRef.current! - Date.now()) / 1000));
      setSecondsLeft(left);
      if (left <= 0 && Date.now() - lastAutoSubmit.current > 5000) {
        lastAutoSubmit.current = Date.now(); // retry a failed auto-submit every 5 s, not every tick
        submitAndFinish(true);
      }
    };
    tick();
    const id = setInterval(tick, 1000);
    document.addEventListener('visibilitychange', tick);
    return () => { clearInterval(id); document.removeEventListener('visibilitychange', tick); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt, submitted]);

  async function sendFlag(attemptId: string, eventType: string) {
    try {
      await flagAttempt(attemptId, eventType);
    } catch {
      pendingFlags.current.push({ attemptId, eventType }); // offline: retry later
    }
  }

  async function retryPendingFlags() {
    const queued = pendingFlags.current;
    pendingFlags.current = [];
    for (const f of queued) await sendFlag(f.attemptId, f.eventType);
  }

  useEffect(() => {
    if (!attempt || attempt.type !== 'document') return;

    LockTask.startLock({ attemptId: attempt.attempt_id });

    const listenerPromise = LockTask.addListener('leaveAttempt', async ({ eventType }) => {
      setFlagCount((n) => n + 1);
      await retryPendingFlags();
      await sendFlag(attempt.attempt_id, eventType);
    });

    return () => {
      LockTask.stopLock();
      listenerPromise.then((l) => l.remove());
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt]);

  async function submitAndFinish(force = false) {
    if (submittingRef.current || !attempt) return;
    const unanswered = attempt.type === 'document' ? 0
      : attempt.questions.length - Object.keys(answersRef.current).length;
    if (!force && unanswered > 0
        && !window.confirm(`You have ${unanswered} unanswered question${unanswered === 1 ? '' : 's'}. Submit anyway?`)) {
      return;
    }
    submittingRef.current = true;
    setSubmitting(true);
    setSubmitError('');
    await retryPendingFlags(); // best effort, before the attempt is closed
    const payload = Object.entries(answersRef.current).map(([question_id, chosen_option]) => ({ question_id, chosen_option }));
    try {
      const result = await submitTestAttempt(attempt.attempt_id, payload);
      try { sessionStorage.removeItem(answersKey(attempt.attempt_id)); } catch { /* ignore */ }
      setSubmitted({ score: result.score ?? null, total: result.total ?? null });
    } catch (err) {
      submittingRef.current = false;
      setSubmitError(errText(err, 'Could not submit. Check your connection and try again.'));
    } finally {
      setSubmitting(false);
    }
  }

  const clock = secondsLeft === null ? null : `${Math.floor(secondsLeft / 60)}:${String(secondsLeft % 60).padStart(2, '0')}`;
  const timer = clock && <span className={`badge ${secondsLeft! < 60 ? 'badge-danger' : ''}`}>⏱ {clock}</span>;
  const submitButton = (
    <button style={{ marginTop: 12 }} onClick={() => submitAndFinish()} disabled={submitting}>
      {submitting ? 'Submitting…' : 'Submit'}
    </button>
  );

  if (loadError) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', minHeight: '100vh', padding: 24, textAlign: 'center' }}>
        <h1>Can't open this test</h1>
        <p className="error">{loadError}</p>
        <Link to="/home">Back to dashboard</Link>
      </div>
    );
  }

  if (!attempt) {
    return (
      <LoadingScreen messages={['Opening your test…', 'Loading the questions…']} />
    );
  }

  if (submitted) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', minHeight: '100vh', padding: 24, textAlign: 'center' }}>
        <h1>Submitted</h1>
        <p style={{ fontSize: 20, color: 'var(--ink)', marginTop: 8 }}>
          {submitted.score === null ? 'Awaiting grading from your teacher.' : `Score: ${submitted.score}/${submitted.total}`}
        </p>
        <Link to="/home">Back to dashboard</Link>
      </div>
    );
  }

  if (attempt.type === 'document') {
    return (
      <div style={{ padding: 12 }}>
        <div className="row" style={{ marginBottom: 8 }}>
          <h1>Locked test</h1>
          <div className="hstack">{timer}{flagCount > 0 && <span className="badge badge-danger">⚠ logged {flagCount}x</span>}</div>
        </div>
        {!isNative && (
          <p className="error" role="alert">
            You are in a web browser, so the screen lock is not active and leaving this page is not
            monitored. Your institute may require the Wandor app for locked tests.
          </p>
        )}
        <div className="hstack" style={{ margin: '10px 0 8px', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-sm" onClick={() => void refreshPaper()} disabled={docRefreshing}>
            {docRefreshing ? 'Reloading…' : 'Paper not showing? Reload it'}
          </button>
          {docRefreshFailed && (
            <span className="error" role="alert" style={{ fontSize: 13 }}>
              Could not reload the paper. Check your connection and try again. Your timer keeps running.
            </span>
          )}
        </div>
        <iframe
          key={docKey}
          src={resolveApiUrl(docUrl || attempt.document_url || "")}
          style={{ width: '100%', height: 'calc(100vh - 100px)', border: '1px solid var(--paper-line)' }}
          title="Test document"
        />
        {submitError && <p className="error">{submitError}</p>}
        {submitButton}
      </div>
    );
  }

  return (
    <div style={{ maxWidth: 720, margin: '0 auto', padding: '24px 16px 48px' }}>
      <div className="row"><h1>MCQ test</h1>{timer}</div>
      <div className="stack">
        {attempt.questions.map((q, i) => (
          <div className="card" key={q.id}>
            <p style={{ color: 'var(--ink)', fontWeight: 600, marginBottom: 8 }}>{i + 1}. {q.text}</p>
            <div className="stack">
              {OPTIONS.map((opt) => (
                <label key={opt} className="omr-option" htmlFor={`${q.id}-${opt}`}>
                  <input
                    id={`${q.id}-${opt}`}
                    type="radio"
                    name={q.id}
                    checked={answers[q.id] === opt}
                    onChange={() => setAnswers((prev) => ({ ...prev, [q.id]: opt }))}
                  />
                  <span className="omr-bubble" />
                  {optionText(q, opt)}
                </label>
              ))}
            </div>
          </div>
        ))}
      </div>
      {submitError && <p className="error">{submitError}</p>}
      {submitButton}
    </div>
  );
}
