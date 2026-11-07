import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  myChild, myChildAttendance, myChildTests,
  getChildFeesPayable, createParentPaymentOrder, verifyParentFeePayment, MyFee,
  myChildAnnouncements, myChildClasses, myRequests, sendParentRequest, downloadChildReport, myChildAttendanceMonthly,
  Announcement, DirectMessage, myParentMessages, ClassOut, ParentRequest, RequestKind, AttendanceMonth,
} from '../api/client';
import PayableFees from '../components/PayableFees';
import Layout from '../components/Layout';
import { ListSkeleton, EmptyState, ErrorState, useLoadErrors } from '../components/ListState';
import { Icon } from '../components/icons';
import { parseUtc } from '../lib/money';
import '../components/student-dash.css';
import '../components/parent-dash.css';

interface Child { id: string; name: string; batch_name: string | null; }
interface AttendanceSummary { total_classes: number; present_count: number; attendance_pct: number; late_count?: number; }
interface TestAttempt {
  id: string; test_title: string; submitted_at: string | null; score: number | null;
  max_score: number | null; graded_at: string | null; is_flagged: boolean;
}

const rupees = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`;
const initials = (n: string) => n.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join('') || '?';
const day = (iso: string) => parseUtc(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });

export default function ParentDashboard() {
  const [child, setChild] = useState<Child | null>(null);
  const [attendance, setAttendance] = useState<AttendanceSummary | null>(null);
  const [fees, setFees] = useState<MyFee[]>([]);
  const [onlineAvailable, setOnlineAvailable] = useState(false);
  const [tests, setTests] = useState<TestAttempt[]>([]);
  const [feesLoaded, setFeesLoaded] = useState(false);
  const [testsLoaded, setTestsLoaded] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [monthly, setMonthly] = useState<AttendanceMonth[]>([]);
  const [announcements, setAnnouncements] = useState<Announcement[]>([]);
  const [teacherMsgs, setTeacherMsgs] = useState<DirectMessage[]>([]);
  const [annLoaded, setAnnLoaded] = useState(false);
  const [classes, setClasses] = useState<ClassOut[]>([]);
  const [classesLoaded, setClassesLoaded] = useState(false);
  const [showAllAnn, setShowAllAnn] = useState(false);
  const [requests, setRequests] = useState<ParentRequest[]>([]);
  const [reqLoaded, setReqLoaded] = useState(false);
  const [kind, setKind] = useState<RequestKind>('message');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [prefTime, setPrefTime] = useState('');
  const [sending, setSending] = useState(false);
  const [formMsg, setFormMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [reportErr, setReportErr] = useState('');
  const loc = useLocation();
  const le = useLoadErrors();

  function loadRequests() {
    myRequests().then((r) => { setRequests(r); le.set('requests', false); }).catch(() => le.set('requests', true)).finally(() => setReqLoaded(true));
  }

  function openForm(k: RequestKind) {
    setKind(k);
    setFormMsg(null);
    document.getElementById('contact')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  async function submitRequest(e: React.FormEvent) {
    e.preventDefault();
    if (sending) return;
    setSending(true); setFormMsg(null);
    try {
      await sendParentRequest({
        kind, body: body.trim(),
        ...(kind === 'message' && subject.trim() ? { subject: subject.trim() } : {}),
        ...(kind === 'ptm' ? { preferred_time: prefTime.trim() } : {}),
      });
      setBody(''); setSubject(''); setPrefTime('');
      setFormMsg({ ok: true, text: kind === 'ptm' ? 'Meeting request sent. The teacher will see it on their dashboard.' : 'Message sent. The teacher will see it on their dashboard.' });
      loadRequests();
    } catch (err: unknown) {
      const d = (err as { response?: { status?: number; data?: { detail?: unknown } } })?.response;
      const detail = d?.data?.detail;
      setFormMsg({ ok: false, text: d?.status === 429 ? 'You are sending too fast. Please wait a minute.' : typeof detail === 'string' ? detail : 'Could not send. Please check the form and try again.' });
    } finally { setSending(false); }
  }

  async function downloadReport() {
    if (downloading) return;
    setDownloading(true); setReportErr('');
    try { await downloadChildReport(); } catch { setReportErr('Could not download the report. Please try again.'); }
    finally { setDownloading(false); }
  }

  function loadFees() {
    getChildFeesPayable()
      .then((r) => { setFees(r.fees); setOnlineAvailable(r.online_payment_available); le.set('fees', false); })
      .catch(() => le.set('fees', true))
      .finally(() => setFeesLoaded(true));
  }

  // Everything re-fetches on mount, every 30 s and when the tab regains focus, so numbers stay current.
  useEffect(() => {
    let alive = true;
    const load = () => {
      myChild().then((c) => alive && setChild(c)).catch(() => {});
      myChildAttendance().then((a) => alive && setAttendance(a)).catch(() => {});
      myChildAttendanceMonthly(6).then((m) => alive && setMonthly(m)).catch(() => {});
      myChildTests().then((t) => { if (alive) { setTests(t); le.set('tests', false); } }).catch(() => le.set('tests', true)).finally(() => alive && setTestsLoaded(true));
      loadFees();
      myChildAnnouncements().then((a) => { if (alive) { setAnnouncements(a); le.set('ann', false); } }).catch(() => le.set('ann', true)).finally(() => alive && setAnnLoaded(true));
      myChildClasses().then((c) => { if (alive) { setClasses(c); le.set('classes', false); } }).catch(() => le.set('classes', true)).finally(() => alive && setClassesLoaded(true));
      myParentMessages().then((m) => { if (alive) { setTeacherMsgs(m); le.set('tmsgs', false); } }).catch(() => le.set('tmsgs', true));
      myRequests().then((r) => { if (alive) { setRequests(r); le.set('requests', false); } }).catch(() => le.set('requests', true)).finally(() => alive && setReqLoaded(true));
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
  }, [loc.hash, testsLoaded, feesLoaded, annLoaded, reqLoaded]);

  // ---- derived, all from real data ----
  const first = child ? child.name.split(' ')[0] : 'your child';
  // Upcoming classes (cancelled ones stay visible for a week so the change is seen, same rule as the student's view).
  const upcomingClasses = classes
    .filter((c) => (c.status === 'cancelled' ? +parseUtc(c.end_time) > now - 7 * 864e5 : +parseUtc(c.end_time) > now))
    .sort((a, b) => +parseUtc(a.start_time) - +parseUtc(b.start_time));
  const hasAtt = !!attendance && attendance.total_classes > 0;
  const attPct = hasAtt ? Math.round(attendance!.attendance_pct) : null;
  const absent = hasAtt ? attendance!.total_classes - attendance!.present_count : 0;
  const lateN = hasAtt ? (attendance!.late_count || 0) : 0;
  const onTimeN = hasAtt ? attendance!.present_count - lateN : 0;
  const maxMonth = Math.max(1, ...monthly.map((m) => m.total));
  const monthName = (k: string) => new Date(+k.slice(0, 4), +k.slice(5) - 1, 1).toLocaleDateString(undefined, { month: 'short' });
  const hasMonthly = monthly.some((m) => m.total > 0);

  const submitted = tests.filter((t) => t.submitted_at);
  const scored = submitted.filter((t) => t.score !== null && !!t.max_score);
  const pctOf = (t: TestAttempt) => Math.round(((t.score as number) / (t.max_score as number)) * 100);
  const avg = scored.length ? Math.round(scored.reduce((s, t) => s + ((t.score as number) / (t.max_score as number)) * 100, 0) / scored.length) : null;
  const recentScores = scored.slice(0, 3);
  const best = scored.length >= 2 ? [...scored].sort((a, b) => pctOf(b) - pctOf(a))[0] : null;
  const weakest = scored.length >= 2 ? [...scored].sort((a, b) => pctOf(a) - pctOf(b))[0] : null;
  const label = (t: TestAttempt): [string, string] => {
    if (t.score === null) return ['Awaiting grading', 'wait'];
    const p = pctOf(t);
    return p >= 80 ? ['Excellent', ''] : p >= 60 ? ['Good', 'mid'] : ['Needs focus', 'low'];
  };

  const left = (f: MyFee) => Math.max(0, Math.round((f.amount_due - f.amount_paid) * 100) / 100);
  const unpaid = fees.filter((f) => !f.is_paid && left(f) > 0);
  const due = unpaid.reduce((s, f) => s + left(f), 0);
  const nextDue = [...unpaid].sort((a, b) => +parseUtc(a.due_date) - +parseUtc(b.due_date))[0];
  const lastPayment = fees.flatMap((f) => f.payments).filter((p) => p.paid_at).sort((a, b) => +parseUtc(b.paid_at!) - +parseUtc(a.paid_at!))[0];

  const alerts: string[] = [];
  unpaid.forEach((f) => {
    const days = Math.ceil((+parseUtc(f.due_date) - now) / 864e5);
    const what = f.description || 'Fee';
    if (days < 0) alerts.push(`Fee overdue: ${what}, ${rupees(left(f))} was due ${day(f.due_date)}`);
    else if (days <= 7) alerts.push(`Fee due ${days === 0 ? 'today' : `in ${days} day${days === 1 ? '' : 's'}`}: ${what}, ${rupees(left(f))}`);
  });
  if (attPct !== null && attPct < 75) alerts.push(`${first}'s attendance is ${attPct}%, below 75%`);
  const waiting = submitted.filter((t) => t.score === null).length;
  if (waiting > 0) alerts.push(`${waiting} test${waiting === 1 ? ' is' : 's are'} waiting to be graded`);
  submitted.filter((t) => t.is_flagged).slice(0, 2).forEach((t) => alerts.push(`${t.test_title} was flagged by the teacher`));

  const metric = (icon: string, lab: string, value: React.ReactNode, sub?: string) => (
    <article className="st-metric"><div className="st-metric-icon">{icon}</div><div><div className="st-metric-label">{lab}</div><div className="st-metric-value">{value}</div>{sub && <small style={{ display: 'block', color: 'var(--td-muted)', fontSize: 10, marginTop: 3 }}>{sub}</small>}</div></article>
  );

  return (
    <Layout>
      <div className="pr st">
        <section className="td-hero">
          <div className="td-hero-copy">
            <div className="td-eyebrow">Your family · Your learning partner</div>
            <h1>Every step forward<br />starts together.</h1>
            <p>Keep an eye on progress, stay close to the classroom and celebrate every milestone along the way.</p>
            <div className="td-rule" />
          </div>
          <div className="pr-child">
            <div className="pr-avatar">{child ? initials(child.name) : '·'}</div>
            <div className="pr-child-info"><strong>{child ? child.name : 'Loading…'}</strong><small>{child ? (child.batch_name || 'No batch yet') : ' '}</small></div>
          </div>
        </section>

        <section className="st-metrics" aria-label="Child overview">
          {metric('▦', 'Attendance', attPct === null ? '—' : `${attPct}%`, hasAtt ? `${attendance!.present_count} of ${attendance!.total_classes} classes` : 'No classes marked yet')}
          {metric('★', 'Academic average', avg === null ? '—' : `${avg}%`, scored.length ? `Across ${scored.length} graded test${scored.length === 1 ? '' : 's'}` : 'After the first graded test')}
          {metric('▣', 'Tests completed', testsLoaded ? String(submitted.length) : '—', 'Submitted by ' + first)}
          {metric('₹', 'Fee status', !feesLoaded ? '—' : fees.length === 0 ? 'No fees' : due > 0 ? `${rupees(due)} due` : 'Paid ✓', nextDue ? `Next due: ${day(nextDue.due_date)}` : fees.length ? 'All fees cleared' : 'Nothing to pay yet')}
        </section>

        <section className="pr-grid">
          <article className="td-panel pr-section" id="attendance">
            <div className="td-head"><h2>Attendance overview</h2></div>
            <div className="pr-att">
              <div className="st-donut" style={{ background: `conic-gradient(var(--td-red) 0 ${attPct ?? 0}%, var(--td-card-2) ${attPct ?? 0}%)` }}><strong>{attPct === null ? '—' : `${attPct}%`}</strong></div>
              <div className="pr-legend">
                {hasAtt ? (<>
                  <div className="pr-legend-row"><span><i className="pr-dot" />Present</span><strong>{onTimeN} {onTimeN === 1 ? 'class' : 'classes'}</strong></div>
                  <div className="pr-legend-row"><span><i className="pr-dot amber" />Late</span><strong>{lateN} {lateN === 1 ? 'class' : 'classes'}</strong></div>
                  <div className="pr-legend-row"><span><i className="pr-dot red" />Absent</span><strong>{absent} {absent === 1 ? 'class' : 'classes'}</strong></div>
                </>) : <p className="td-empty" style={{ margin: 0 }}>Attendance appears here once the teacher marks a class.</p>}
              </div>
            </div>
            {hasMonthly && (
              <div className="pr-months">
                <div className="pr-months-title">Monthly attendance</div>
                <div className="pr-chart" role="img" aria-label={`Monthly attendance: ${monthly.map((m) => `${monthName(m.month)} ${m.on_time} on time, ${m.late} late, ${m.absent} absent`).join('; ')}`}>
                  {monthly.map((m) => (
                    <div className="pr-col" key={m.month} title={`${monthName(m.month)}: ${m.on_time} on time, ${m.late} late, ${m.absent} absent`}>
                      <div className="pr-bar" style={{ height: `${Math.max((m.total / maxMonth) * 100, m.total ? 8 : 0)}%` }}>
                        {m.on_time > 0 && <i className="ok" style={{ flex: m.on_time }} />}
                        {m.late > 0 && <i className="late" style={{ flex: m.late }} />}
                        {m.absent > 0 && <i className="abs" style={{ flex: m.absent }} />}
                      </div>
                      <span>{monthName(m.month)}</span>
                    </div>
                  ))}
                </div>
                <div className="pr-key"><span><i className="ok" />Present</span><span><i className="late" />Late</span><span><i className="abs" />Absent</span></div>
              </div>
            )}
            {hasAtt && <div className="pr-note">{attPct! >= 75 ? `${first} is attending regularly.` : `${first} is below the 75% attendance mark.`}</div>}
          </article>

          <article className="td-panel pr-section" id="performance">
            <div className="td-head"><h2>Academic performance</h2><Link className="td-link" to={{ pathname: '/parent', hash: '#scores' }}>View details →</Link></div>
            <div className="st-perf">
              <div className="st-donut" style={{ background: `conic-gradient(var(--td-red) 0 ${avg ?? 0}%, var(--td-card-2) ${avg ?? 0}%)` }}><strong>{avg === null ? '—' : `${avg}%`}</strong></div>
              <div className="st-subjects">
                {recentScores.length === 0 ? (
                  <p className="td-empty" style={{ margin: 0 }}>Scores show here after the first graded test.</p>
                ) : recentScores.map((t) => (
                  <div key={t.id}><div className="st-subject"><span title={t.test_title}>{t.test_title}</span><strong>{pctOf(t)}%</strong></div><div className="st-line"><i style={{ width: `${pctOf(t)}%` }} /></div></div>
                ))}
              </div>
            </div>
            {best && weakest && best.id !== weakest.id && <div className="pr-note">Strongest: {best.test_title} · Needs focus: {weakest.test_title}</div>}
          </article>

          <div className="pr-stack">
            <article className="pr-attn">
              <div className="pr-attn-title">Needs your attention</div>
              {alerts.length === 0 ? <div className="pr-attn-ok">Nothing needs your attention right now.</div> : alerts.slice(0, 4).map((a, i) => <div className="pr-attn-row" key={i}>{a}</div>)}
            </article>
            <article className="td-panel pr-section" id="tests">
              <div className="td-head"><h2>Recent test results</h2><Link className="td-link" to={{ pathname: '/parent', hash: '#scores' }}>View all →</Link></div>
              {!testsLoaded ? <><div className="td-skel" /><div className="td-skel" /></> : submitted.length === 0 ? (
                <p className="td-empty">Scores show up here after {first} submits a test.</p>
              ) : (
                <table className="pr-table">
                  <thead><tr><th>Assessment</th><th>Score</th><th>Status</th></tr></thead>
                  <tbody>
                    {submitted.slice(0, 3).map((t) => { const [txt, cls] = label(t); return (
                      <tr key={t.id}><td>{t.test_title}</td><td>{t.score !== null ? `${t.score}${t.max_score != null ? `/${t.max_score}` : ''}` : '—'}</td><td><span className={`pr-status ${cls}`}>{txt}</span></td></tr>
                    ); })}
                  </tbody>
                </table>
              )}
            </article>
          </div>
        </section>

        <section className="pr-lower">
          <article className="td-panel pr-section" id="fees">
            <div className="td-head"><h2>Fees &amp; payments</h2><Link className="td-link" to={{ pathname: '/parent', hash: '#fees-list' }}>Payment history →</Link></div>
            {!feesLoaded ? <div className="td-skel" /> : fees.length === 0 ? (
              <p className="td-empty">No fee records yet. Fees set by the teacher will appear here.</p>
            ) : (<>
              <div className="pr-fee">
                <div className="pr-fee-state"><div className={`pr-tick ${due > 0 ? 'due' : ''}`}>{due > 0 ? '!' : '✓'}</div><div>{due > 0 ? `${unpaid.length} fee${unpaid.length === 1 ? '' : 's'} pending` : 'All fees paid'}<small>{due > 0 ? 'Pay below, online or directly to the teacher' : 'Your account is up to date'}</small></div></div>
                <div className="pr-fee-amt">
                  {due > 0 ? <><strong>{rupees(due)}</strong><small>Total due</small></> : lastPayment ? <><strong>{rupees(lastPayment.amount)}</strong><small>Last paid · {day(lastPayment.paid_at!)}</small></> : <strong>{rupees(0)}</strong>}
                </div>
              </div>
              {nextDue && <div className="pr-note">Next due: {nextDue.description || 'Fee'} · {rupees(left(nextDue))} · {day(nextDue.due_date)}</div>}
            </>)}
          </article>

          <article className="td-panel">
            <div className="td-head"><h2>Quick actions</h2></div>
            <div className="pr-quick">
              <Link className="pr-qa" to={{ pathname: '/parent', hash: '#attendance' }}><Icon name="check" /><span>View attendance</span></Link>
              <Link className="pr-qa" to={{ pathname: '/parent', hash: '#scores' }}><Icon name="test" /><span>Test scores</span></Link>
              <Link className="pr-qa" to={{ pathname: '/parent', hash: '#fees-list' }}><Icon name="fees" /><span>Pay fees</span></Link>
              <button type="button" className="pr-qa" onClick={() => openForm('message')}><Icon name="mail" /><span>Message teacher</span></button>
              <button type="button" className="pr-qa" onClick={() => openForm('ptm')}><Icon name="calendar" /><span>Request PTM</span></button>
              <button type="button" className="pr-qa" onClick={downloadReport} disabled={downloading}><Icon name="download" /><span>{downloading ? 'Preparing…' : 'Download report'}</span></button>
            </div>
            {reportErr && <div className="pr-note" role="alert">{reportErr}</div>}
          </article>
        </section>

        <section className="pr-lower" style={{ gridTemplateColumns: '1fr' }}>
          <article className="td-panel pr-section" id="classes">
            <div className="td-head"><h2>Class schedule</h2></div>
            {!classesLoaded ? <><div className="td-skel" /><div className="td-skel" /></> : upcomingClasses.length === 0 && le.failed.classes ? (
              <ErrorState message="Could not load the class schedule." onRetry={le.retry} />
            ) : upcomingClasses.length === 0 ? (
              <p className="td-empty">No upcoming classes. Classes your teacher schedules for {first} show up here, including any that get cancelled.</p>
            ) : upcomingClasses.slice(0, 6).map((c) => (
              <div className="pr-ann" key={c.id} style={{ opacity: c.status === 'cancelled' ? 0.75 : 1 }}>
                <div className="pr-ann-top">
                  <strong style={{ textDecoration: c.status === 'cancelled' ? 'line-through' : 'none' }}>{c.subject} · {c.batch_name}</strong>
                  <small>{c.status === 'cancelled' ? 'Cancelled' : 'Scheduled'}</small>
                </div>
                <small>{parseUtc(c.start_time).toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}</small>
              </div>
            ))}
          </article>
        </section>

        <section className="pr-lower pr-comm">
          <article className="td-panel pr-section" id="announcements">
            <div className="td-head"><h2>Announcements</h2>{announcements.length > 3 && <button type="button" className="td-link pr-linkbtn" onClick={() => setShowAllAnn((v) => !v)}>{showAllAnn ? 'Show fewer' : `Show all ${announcements.length}`}</button>}</div>
            {!annLoaded ? <><div className="td-skel" /><div className="td-skel" /></> : announcements.length === 0 && le.failed.ann ? (
              <ErrorState message="Could not load announcements." onRetry={le.retry} />
            ) : announcements.length === 0 ? (
              <p className="td-empty">No announcements yet. Notices from {first}&apos;s teacher show up here.</p>
            ) : (showAllAnn ? announcements : announcements.slice(0, 3)).map((a) => (
              <div className="pr-ann" key={a.id}>
                <div className="pr-ann-top"><strong>{a.priority === 'important' && <span className="badge badge-flag" style={{ marginRight: 6 }}>Important</span>}{a.title}</strong><small>{day(a.created_at)}</small></div>
                <p>{a.body}</p>
                <small>{a.batch_name ? `For ${a.batch_name}` : 'For all batches'}{a.author_name ? ` · ${a.author_name}` : ''}</small>
              </div>
            ))}
          </article>

          <article className="td-panel pr-section" id="contact">
            <div className="td-head"><h2>Contact the teacher</h2></div>
            <div className="pr-tabs" role="tablist" aria-label="Type of request">
              <button type="button" role="tab" aria-selected={kind === 'message'} className={kind === 'message' ? 'on' : ''} onClick={() => { setKind('message'); setFormMsg(null); }}>Message</button>
              <button type="button" role="tab" aria-selected={kind === 'ptm'} className={kind === 'ptm' ? 'on' : ''} onClick={() => { setKind('ptm'); setFormMsg(null); }}>Request PTM</button>
            </div>
            <form className="pr-form" onSubmit={submitRequest}>
              {kind === 'message' && (<>
                <label htmlFor="pr-subject">Subject (optional)</label>
                <input id="pr-subject" value={subject} maxLength={120} onChange={(e) => setSubject(e.target.value)} placeholder="e.g. Maths homework" />
              </>)}
              {kind === 'ptm' && (<>
                <label htmlFor="pr-time">When suits you?</label>
                <input id="pr-time" value={prefTime} maxLength={120} required onChange={(e) => setPrefTime(e.target.value)} placeholder="e.g. Saturday after 5 pm" />
              </>)}
              <label htmlFor="pr-body">{kind === 'ptm' ? 'What would you like to discuss?' : 'Your message'}</label>
              <textarea id="pr-body" rows={4} value={body} maxLength={1500} required onChange={(e) => setBody(e.target.value)} placeholder={kind === 'ptm' ? `A few words on what you want to talk about for ${first}` : `Write to ${first}'s teacher`} />
              <button className="btn" type="submit" disabled={sending || !body.trim() || (kind === 'ptm' && !prefTime.trim())}>{sending ? 'Sending…' : kind === 'ptm' ? 'Send meeting request' : 'Send message'}</button>
              {formMsg && <div className={`pr-form-msg ${formMsg.ok ? 'ok' : 'err'}`} role="status">{formMsg.text}</div>}
            </form>

            {(teacherMsgs.length > 0 || le.failed.tmsgs) && (
              <div className="pr-reqs">
                <div className="pr-reqs-title">Messages from teachers</div>
                {teacherMsgs.length === 0 && <ErrorState message="Could not load messages from teachers." onRetry={le.retry} />}
                {teacherMsgs.slice(0, 5).map((m) => (
                  <div className="pr-req" key={m.id}>
                    <div className="pr-req-top"><strong>{m.from_name || 'Your teacher'}</strong></div>
                    <small>{day(m.created_at)}</small>
                    <p>{m.body}</p>
                  </div>
                ))}
              </div>
            )}

            <div className="pr-reqs">
              <div className="pr-reqs-title">Your messages &amp; requests</div>
              {!reqLoaded ? <div className="td-skel" /> : requests.length === 0 && le.failed.requests ? (
                <ErrorState message="Could not load your messages." onRetry={le.retry} />
              ) : requests.length === 0 ? (
                <p className="td-empty">Nothing sent yet.</p>
              ) : requests.slice(0, 5).map((r) => (
                <div className="pr-req" key={r.id}>
                  <div className="pr-req-top">
                    <strong>{r.kind === 'ptm' ? 'PTM request' : (r.subject || 'Message')}</strong>
                    <span className={`pr-status ${r.status === 'resolved' ? '' : r.status === 'seen' ? 'mid' : 'wait'}`}>{r.status === 'resolved' ? (r.reply ? 'Answered' : 'Closed') : r.status === 'seen' ? 'Seen by teacher' : 'Sent'}</span>
                  </div>
                  <small>{day(r.created_at)}{r.kind === 'ptm' && r.preferred_time ? ` · ${r.preferred_time}` : ''}</small>
                  <p>{r.body}</p>
                  {r.reply && <div className="pr-reply"><b>Teacher&apos;s reply</b>{r.reply}</div>}
                </div>
              ))}
            </div>
          </article>
        </section>

        {/* ---- Full lists (everything the page already did) ---- */}
        <div className="section-heading pr-all pr-section" id="fees-list"><div><span className="eyebrow">STAY UP TO DATE</span><h2>Fees</h2></div></div>
        {!feesLoaded ? (
          <ListSkeleton rows={2} />
        ) : fees.length === 0 && le.failed.fees ? (
          <ErrorState message="Could not load the fee records." onRetry={loadFees} />
        ) : fees.length === 0 ? (
          <EmptyState title="No fee records yet" hint="Fees set by the teacher will appear here, with a way to pay online if it is switched on." />
        ) : (
          <PayableFees fees={fees} onlineAvailable={onlineAvailable} createOrder={createParentPaymentOrder} verify={verifyParentFeePayment} reload={loadFees} descriptionPrefix={child?.name} />
        )}

        <div className="section-heading pr-all pr-section" id="scores"><div><span className="eyebrow">PROGRESS REPORT</span><h2>Test scores</h2></div></div>
        {!testsLoaded ? (
          <ListSkeleton rows={2} />
        ) : tests.length === 0 && le.failed.tests ? (
          <ErrorState message="Could not load the test scores." onRetry={le.retry} />
        ) : tests.length === 0 ? (
          <EmptyState title="No completed tests yet" hint="Scores show up here after your child submits a test." />
        ) : (
          <div className="card" style={{ padding: 0 }}>
            <table>
              <thead><tr><th>Test</th><th>Submitted</th><th>Score</th></tr></thead>
              <tbody>
                {tests.map((t) => (
                  <tr key={t.id}>
                    <td>{t.test_title}</td>
                    <td>{t.submitted_at ? parseUtc(t.submitted_at).toLocaleDateString() : '—'}</td>
                    <td>
                      {t.score != null ? `${t.score}${t.max_score != null ? `/${t.max_score}` : ''}` : t.submitted_at ? 'Awaiting grading' : '—'}
                      {t.is_flagged && <span className="badge badge-danger" style={{ marginLeft: 6 }}>flagged</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Layout>
  );
}
