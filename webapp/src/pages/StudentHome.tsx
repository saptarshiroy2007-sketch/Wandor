import { useEffect, useState } from 'react';
import LoadingScreen from '../components/LoadingScreen';
import { Link, useLocation } from 'react-router-dom';
import {
  myAttendanceSummary, listAvailableTests, getMyFees, createPaymentOrder, verifyFeePayment, listMyClasses,
  listMyAttempts, getMyStudentProfile, myAnnouncements, ClassOut, AttemptOut, MyFee, Announcement, DirectMessage, sendInquiry, myInquiries, myMessagesFromTeachers,
} from '../api/client';
import PayableFees from '../components/PayableFees';
import Layout from '../components/Layout';
import { ListSkeleton, EmptyState, ErrorState, useLoadErrors } from '../components/ListState';
import { parseUtc } from '../lib/money';
import '../components/student-dash.css';

interface AttendanceSummary { total_classes: number; present_count: number; attendance_pct: number; late_count?: number; }
interface TestOut { id: string; title: string; test_type: string; duration_minutes: number; batch_name?: string | null; }

const timeParts = (d: Date) => {
  const [t, ap] = d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', hour12: true }).split(' ');
  return { t, ap };
};
const rupees = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`;
function ago(d: Date, nowMs: number): string {
  const mins = Math.max(1, Math.round((nowMs - +d) / 60000));
  if (mins < 60) return `${mins} min ago`;
  const h = Math.round(mins / 60);
  if (h < 24) return `${h} hour${h === 1 ? '' : 's'} ago`;
  const days = Math.round(h / 24);
  return `${days} day${days === 1 ? '' : 's'} ago`;
}

export default function StudentHome() {
  const [attendance, setAttendance] = useState<AttendanceSummary | null>(null);
  const [tests, setTests] = useState<TestOut[]>([]);
  const [classes, setClasses] = useState<ClassOut[]>([]);
  const [attempts, setAttempts] = useState<AttemptOut[]>([]);
  const [classesLoaded, setClassesLoaded] = useState(false);
  const [testsLoaded, setTestsLoaded] = useState(false);
  const [attemptsLoaded, setAttemptsLoaded] = useState(false);
  const [name, setName] = useState<string | null>(null);
  const [profileDone, setProfileDone] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [fees, setFees] = useState<MyFee[]>([]);
  const [feesLoaded, setFeesLoaded] = useState(false);
  const [announcements, setAnnouncements] = useState<Announcement[]>([]);
  const [inquiries, setInquiries] = useState<DirectMessage[]>([]);
  const [fromTeachers, setFromTeachers] = useState<DirectMessage[]>([]);
  const [inqText, setInqText] = useState('');
  const [inqBusy, setInqBusy] = useState(false);
  const [inqMsg, setInqMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [annLoaded, setAnnLoaded] = useState(false);
  const [showAllAnn, setShowAllAnn] = useState(false);
  const [onlineAvailable, setOnlineAvailable] = useState(false);
  const loc = useLocation();
  const le = useLoadErrors();

  function loadFees() {
    getMyFees().then((r) => { setFees(r.fees); setOnlineAvailable(r.online_payment_available); le.set('fees', false); }).catch(() => le.set('fees', true)).finally(() => setFeesLoaded(true));
  }

  useEffect(() => {
    let alive = true;
    const load = () => {
      myAttendanceSummary().then((a) => alive && setAttendance(a)).catch(() => {});
      listAvailableTests().then((t) => { if (alive) { setTests(t); le.set('tests', false); } }).catch(() => le.set('tests', true)).finally(() => alive && setTestsLoaded(true));
      listMyClasses().then((c) => { if (alive) { setClasses(c); le.set('classes', false); } }).catch(() => le.set('classes', true)).finally(() => alive && setClassesLoaded(true));
      listMyAttempts().then((a) => { if (alive) { setAttempts(a); le.set('attempts', false); } }).catch(() => le.set('attempts', true)).finally(() => alive && setAttemptsLoaded(true));
      getMyStudentProfile().then((p) => alive && setName((p.name || '').trim() || null)).catch(() => {}).finally(() => alive && setProfileDone(true));
      myAnnouncements().then((a) => { if (alive) { setAnnouncements(a); le.set('ann', false); } }).catch(() => le.set('ann', true)).finally(() => alive && setAnnLoaded(true));
      myInquiries().then((m) => alive && setInquiries(m)).catch(() => {});
      myMessagesFromTeachers().then((m) => alive && setFromTeachers(m)).catch(() => {});
      loadFees();
    };
    load();
    const tick = setInterval(() => { setNow(Date.now()); load(); }, 30000);
    const onVisible = () => { if (document.visibilityState === 'visible') { setNow(Date.now()); load(); } };
    document.addEventListener('visibilitychange', onVisible);
    window.addEventListener('focus', onVisible);
    return () => { alive = false; clearInterval(tick); document.removeEventListener('visibilitychange', onVisible); window.removeEventListener('focus', onVisible); };
  }, [le.tick]);

  // Sidebar / bottom-tab entries are #anchors on this page.
  useEffect(() => {
    if (!loc.hash) { window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
    document.getElementById(loc.hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [loc.hash, testsLoaded, classesLoaded]);

  const fmt = (iso: string) => parseUtc(iso).toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });

  // ---- derived, all from real data ----
  const upcoming = classes
    .filter((c) => c.status === 'cancelled' ? +parseUtc(c.end_time) > now - 7 * 864e5 : +parseUtc(c.end_time) > now)
    .sort((a, b) => +parseUtc(a.start_time) - +parseUtc(b.start_time));
  const next = upcoming.find((c) => c.status === 'scheduled');
  const nextStart = next ? parseUtc(next.start_time) : null;
  const nextEnd = next ? parseUtc(next.end_time) : null;
  const liveNow = !!(nextStart && +nextStart <= now);
  const inMins = nextStart ? Math.round((+nextStart - now) / 60000) : 0;
  const startsIn = inMins <= 0 ? '' : inMins < 60 ? `in ${inMins} min` : inMins < 1440 ? `in ${Math.floor(inMins / 60)} h ${inMins % 60} min` : `in ${Math.round(inMins / 1440)} day${Math.round(inMins / 1440) === 1 ? '' : 's'}`;

  const submitted = attempts.filter((a) => a.submitted_at);
  const scored = submitted.filter((a) => a.score !== null && !!a.max_score);
  const pctOf = (a: AttemptOut) => ((a.score as number) / (a.max_score as number)) * 100;
  const avg = scored.length ? Math.round(scored.reduce((s, a) => s + pctOf(a), 0) / scored.length) : null;
  const recentScores = scored.slice(0, 3); // my-attempts is newest first

  const due = fees.filter((f) => !f.is_paid).reduce((s, f) => s + Math.max(0, f.amount_due - f.amount_paid), 0);
  const doneIds = new Set(submitted.map((a) => a.test_id));
  const todo = tests.filter((t) => !doneIds.has(t.id));

  type Ev = { at: number; text: string; icon: string };
  const events: Ev[] = [];
  submitted.slice(0, 5).forEach((a) => events.push({ at: +parseUtc(a.submitted_at!), icon: a.score === null ? '▤' : '↗',
    text: a.score === null ? `You submitted ${a.test_title} (awaiting grading)` : `You scored ${Math.round(pctOf(a))}% in ${a.test_title}` }));
  fees.forEach((f) => f.payments.forEach((p) => p.paid_at && events.push({ at: +parseUtc(p.paid_at), icon: '▤', text: `Fee payment of ${rupees(p.amount)} successful` })));
  classes.filter((c) => c.status === 'completed').forEach((c) => events.push({ at: +parseUtc(c.end_time), icon: '✓', text: `Class completed: ${c.subject} · ${c.batch_name}` }));
  const recent = events.filter((e) => e.at <= now).sort((a, b) => b.at - a.at).slice(0, 4);

  const metric = (icon: string, label: string, value: string, extra?: React.ReactNode, id?: string) => (
    <article className="st-metric" id={id}><div className="st-metric-icon">{icon}</div><div><div className="st-metric-label">{label}</div>{extra ?? <div className="st-metric-value">{value}</div>}</div></article>
  );

  async function submitInquiry(e: React.FormEvent) {
    e.preventDefault();
    if (inqBusy || !inqText.trim()) return;
    setInqBusy(true); setInqMsg(null);
    try {
      const m = await sendInquiry(inqText.trim());
      setInquiries((prev) => [m, ...prev]);
      setInqText('');
      setInqMsg({ ok: true, text: 'Sent. Your teacher will see it in their notifications.' });
    } catch (err) {
      const d = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setInqMsg({ ok: false, text: typeof d === 'string' ? d : 'Could not send your message.' });
    } finally { setInqBusy(false); }
  }

  return (
    <Layout>
      <div className="st">
        <section className="td-hero">
          <div className="td-hero-copy">
            <div className="td-eyebrow">Your learning journey</div>
            <h1>{profileDone ? `Hello, ${name || 'Student'}!` : ' '}</h1>
            <p>Keep going! You&apos;re doing great. Every step counts.</p>
            <div className="td-rule" />
          </div>
          <div className="td-stamp">Learn · Achieve · Grow</div>
        </section>

        <section className="st-metrics" aria-label="Student overview">
          {metric('▦', 'Attendance', '', (
            <>
              <div className="st-metric-value">{attendance && attendance.total_classes > 0 ? `${attendance.attendance_pct}%` : '—'}</div>
              {!!attendance?.late_count && (
                <div style={{ fontSize: 12, color: 'var(--muted)' }}>{attendance.late_count} {attendance.late_count === 1 ? 'class' : 'classes'} late</div>
              )}
            </>
          ))}
          {metric('▣', 'Tests Completed', attemptsLoaded ? String(submitted.length) : '—')}
          {metric('★', 'Average Score', avg === null ? '—' : `${avg}%`)}
          {metric('₹', 'Fees Due', '', (
            <div className="st-pay-row">
              <div className="st-metric-value">{feesLoaded ? rupees(due) : '—'}</div>
              {due > 0 && <Link className="st-pay-btn" to={{ pathname: '/home', hash: '#fees' }}>{onlineAvailable ? 'Pay Now →' : 'Details →'}</Link>}
            </div>
          ))}
        </section>

        <section className="st-grid">
          <article className="td-next st-section" id="classes">
            <div className="td-next-label"><span className="td-live" />{liveNow ? 'Class in progress' : 'Next Class'}{next && startsIn ? ` · ${startsIn}` : ''}</div>
            {next && nextStart && nextEnd ? (
              <>
                <div className="td-next-time">{timeParts(nextStart).t} <span>{timeParts(nextStart).ap}</span></div>
                <div className="td-next-name">{next.subject} · {next.batch_name}</div>
                <div className="td-next-meta">
                  <span>{nextStart.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</span>
                  <span>{timeParts(nextStart).t} {timeParts(nextStart).ap} – {timeParts(nextEnd).t} {timeParts(nextEnd).ap}</span>
                </div>
                <Link to={{ pathname: '/home', hash: '#timetable' }} className="td-next-btn">View timetable →</Link>
              </>
            ) : (
              <div className="td-next-empty">{classesLoaded ? 'No upcoming classes. New classes from your teacher will show up here.' : <LoadingScreen inline messages={['Loading your timetable…']} />}</div>
            )}
          </article>

          <article className="st-tests st-section">
            <div className="td-head"><h2>Upcoming Tests</h2><Link className="td-link" to={{ pathname: '/home', hash: '#tests' }}>View All →</Link></div>
            {!testsLoaded ? <><div className="td-skel" /><div className="td-skel" /></> : todo.length === 0 ? (
              <p className="td-empty">{tests.length === 0 ? 'No tests yet. When your teacher publishes one, it will show up here.' : 'You are all caught up. No pending tests.'}</p>
            ) : (
              <div className="st-list">
                {todo.slice(0, 3).map((t) => (
                  <Link className="st-test" to={`/test/${t.id}`} key={t.id}>
                    <div className="st-tile">MIN<strong>{t.duration_minutes}</strong></div>
                    <div className="st-test-info"><strong>{t.title}</strong><small>{t.batch_name || 'All batches'} · {t.test_type === 'mcq_auto' ? 'MCQ' : 'Document'}</small></div>
                    <span className="st-chevron">›</span>
                  </Link>
                ))}
              </div>
            )}
          </article>
        </section>

        <section className="st-lower">
          <article className="td-panel st-section" id="results">
            <div className="td-head"><h2>Your Performance</h2><Link className="td-link" to={{ pathname: '/home', hash: '#my-results' }}>Detailed Report →</Link></div>
            <div className="st-perf">
              <div className="st-donut" style={{ background: `conic-gradient(var(--td-red) 0 ${avg ?? 0}%, var(--td-card-2) ${avg ?? 0}%)` }}><strong>{avg === null ? '—' : `${avg}%`}</strong></div>
              <div className="st-subjects">
                {recentScores.length === 0 ? (
                  <p className="td-empty" style={{ margin: 0 }}>Your scores will show here after your first graded test.</p>
                ) : recentScores.map((a) => (
                  <div key={a.id}><div className="st-subject"><span title={a.test_title}>{a.test_title}</span><strong>{Math.round(pctOf(a))}%</strong></div><div className="st-line"><i style={{ width: `${Math.round(pctOf(a))}%` }} /></div></div>
                ))}
              </div>
            </div>
          </article>

          <article className="td-panel">
            <div className="td-head"><h2>Recent Activity</h2></div>
            {!attemptsLoaded ? <><div className="td-skel" /><div className="td-skel" /></> : recent.length === 0 ? (
              <p className="td-empty">Your test results, fee payments and completed classes will show up here.</p>
            ) : recent.map((e, i) => (
              <div className="td-activity" key={i}>
                <div className="td-activity-icon" style={{ fontSize: 13 }}>{e.icon}</div>
                <div className="td-activity-text">{e.text}<small>{ago(new Date(e.at), now)}</small></div>
              </div>
            ))}
          </article>

          <article className="st-aim">
            <h2>Aim Higher!</h2>
            <p>Your hard work today builds a brighter future. Keep learning, keep growing.</p>
            <Link to={{ pathname: '/home', hash: '#tests' }}>Take a test →</Link>
          </article>
        </section>

        {/* ---- Full lists (everything the page already did) ---- */}
        <div className="section-heading st-all st-section" id="timetable"><div><span className="eyebrow">ON YOUR TIMETABLE</span><h2>Classes</h2></div></div>
        {!classesLoaded ? (
          <ListSkeleton rows={2} />
        ) : upcoming.length === 0 && le.failed.classes ? (
          <ErrorState message="Could not load your classes." onRetry={le.retry} />
        ) : upcoming.length === 0 ? (
          <EmptyState title="No upcoming classes" hint="New classes from your teacher will show up here." />
        ) : (
          upcoming.map((c) => (
            <div className="card row" key={c.id} style={{ opacity: c.status === 'cancelled' ? 0.7 : 1 }}>
              <div>
                <div style={{ color: 'var(--ink)', textDecoration: c.status === 'cancelled' ? 'line-through' : 'none' }}>{c.subject} — {c.batch_name}</div>
                <p style={{ margin: '2px 0 0' }}>{fmt(c.start_time)}</p>
              </div>
              <span className={`badge ${c.status === 'cancelled' ? 'badge-danger' : ''}`}>{c.status === 'cancelled' ? 'Cancelled' : 'Scheduled'}</span>
            </div>
          ))
        )}

        <div className="section-heading st-all st-section" id="announcements"><div><span className="eyebrow">FROM YOUR TEACHERS</span><h2>Announcements</h2></div></div>
        {!annLoaded ? (
          <ListSkeleton rows={2} />
        ) : announcements.length === 0 && le.failed.ann ? (
          <ErrorState message="Could not load announcements." onRetry={le.retry} />
        ) : announcements.length === 0 ? (
          <EmptyState title="No announcements yet" hint="Notices from your teachers and institute show up here." />
        ) : (
          <>
            {(showAllAnn ? announcements : announcements.slice(0, 3)).map((a) => (
              <div className="card" key={a.id}>
                <div className="row"><strong style={{ color: 'var(--ink)' }}>{a.priority === 'important' && <span className="badge badge-flag" style={{ marginRight: 6 }}>Important</span>}{a.title}</strong><small>{parseUtc(a.created_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}</small></div>
                <p style={{ margin: '6px 0 4px', whiteSpace: 'pre-wrap' }}>{a.body}</p>
                <small>{a.batch_name ? `For ${a.batch_name}` : 'For everyone'}{a.author_name ? ` · ${a.author_name}` : ''}</small>
              </div>
            ))}
            {announcements.length > 3 && (
              <button type="button" className="btn-ghost btn-sm" onClick={() => setShowAllAnn((v) => !v)}>
                {showAllAnn ? 'Show fewer' : `Show all ${announcements.length}`}
              </button>
            )}
          </>
        )}

        <div className="section-heading st-all st-section" id="contact"><div><span className="eyebrow">NEED HELP?</span><h2>Message your teacher</h2></div></div>
        {fromTeachers.slice(0, 5).map((m) => (
          <div className="card" key={m.id}>
            <div className="row"><strong style={{ color: 'var(--ink)' }}>{m.from_name || 'Your teacher'} wrote</strong><small>{parseUtc(m.created_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}</small></div>
            <p style={{ margin: '6px 0 0', whiteSpace: 'pre-wrap' }}>{m.body}</p>
          </div>
        ))}
        <form className="card" onSubmit={submitInquiry}>
          <label htmlFor="inq-body">Ask your teacher to contact you</label>
          <textarea id="inq-body" rows={3} value={inqText} maxLength={1000} required onChange={(e) => setInqText(e.target.value)} placeholder="e.g. Please call me about the physics test" />
          <button className="btn btn-sm" type="submit" disabled={inqBusy || !inqText.trim()}>{inqBusy ? 'Sending…' : 'Send'}</button>
          {inqMsg && <p role={inqMsg.ok ? 'status' : 'alert'} className={inqMsg.ok ? '' : 'error'} style={{ margin: '6px 0 0' }}>{inqMsg.text}</p>}
        </form>
        {inquiries.slice(0, 3).map((m) => (
          <div className="card" key={m.id}>
            <div className="row"><strong style={{ color: 'var(--ink)' }}>You asked</strong><small>{parseUtc(m.created_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}</small></div>
            <p style={{ margin: '6px 0 0', whiteSpace: 'pre-wrap' }}>{m.body}</p>
          </div>
        ))}

        <div className="section-heading st-all st-section" id="fees"><div><span className="eyebrow">YOUR ACCOUNT</span><h2>Fees &amp; Payments</h2></div></div>
        {!feesLoaded ? <ListSkeleton rows={1} /> : fees.length === 0 && le.failed.fees ? (
          <ErrorState message="Could not load your fees." onRetry={loadFees} />
        ) : fees.length === 0 ? (
          <EmptyState title="No fees yet" hint="When your teacher adds a fee, you can see and pay it here." />
        ) : (
          <PayableFees fees={fees} onlineAvailable={onlineAvailable} createOrder={createPaymentOrder} verify={verifyFeePayment} reload={loadFees} />
        )}

        <div className="section-heading st-all st-section" id="tests"><div><span className="eyebrow">CHALLENGE YOURSELF</span><h2>Tests &amp; Assignments</h2></div></div>
        {!testsLoaded ? (
          <ListSkeleton rows={2} />
        ) : tests.length === 0 && le.failed.tests ? (
          <ErrorState message="Could not load your tests." onRetry={le.retry} />
        ) : tests.length === 0 ? (
          <EmptyState title="No tests available yet" hint="When your teacher publishes a test, you can start it from here." />
        ) : (
          tests.map((t) => (
            <Link to={`/test/${t.id}`} key={t.id} className="card row" style={{ display: 'flex', color: 'inherit' }}>
              <div>
                <div style={{ color: 'var(--ink)' }}>{t.title}</div>
                <p style={{ margin: '2px 0 0' }}>{t.duration_minutes} min{doneIds.has(t.id) ? ' · submitted' : ''}</p>
              </div>
              <span className="badge">{t.test_type === 'mcq_auto' ? 'MCQ' : 'Document'}</span>
            </Link>
          ))
        )}

        <div className="section-heading st-all st-section" id="my-results"><div><span className="eyebrow">HOW YOU DID</span><h2>My results</h2></div></div>
        {!attemptsLoaded ? <ListSkeleton rows={1} /> : submitted.length === 0 && le.failed.attempts ? (
          <ErrorState message="Could not load your results." onRetry={le.retry} />
        ) : submitted.length === 0 ? (
          <EmptyState title="No results yet" hint="Submit a test and your score will appear here." />
        ) : submitted.map((a) => (
          <div className="card row" key={a.id}>
            <div>
              <div style={{ color: 'var(--ink)' }}>{a.test_title}</div>
              <p style={{ margin: '2px 0 0' }}>{fmt(a.submitted_at!)}</p>
            </div>
            <span className="badge">{a.score === null ? 'Awaiting grading' : `${a.score}/${a.max_score}`}</span>
          </div>
        ))}
      </div>
    </Layout>
  );
}
