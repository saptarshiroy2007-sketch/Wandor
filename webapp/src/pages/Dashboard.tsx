import { useEffect, useState } from 'react';
import LoadingScreen from '../components/LoadingScreen';
import { Link } from 'react-router-dom';
import { listClasses, cancelClass, getMyProfile, listStudents, listParentRequests, TeacherParentRequest } from '../api/client';
import ParentInbox from '../components/ParentInbox';
import TeacherMessages from '../components/TeacherMessages';
import { useTeacherMode } from '../lib/teacherMode';
import { listBatches } from '../api/client';
import Layout from '../components/Layout';
import { Icon } from '../components/icons';
import { ListSkeleton, EmptyState, ErrorState, useLoadErrors } from '../components/ListState';
import { parseUtc } from '../lib/money';
import '../components/teacher-dash.css';

interface ClassSession {
  id: string;
  batch_id: string;
  batch_name: string;
  subject: string;
  start_time: string;
  end_time?: string;
  status: string;
}


function greeting(d: Date): string {
  const h = d.getHours();
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}

const timeParts = (d: Date) => {
  const [t, ap] = d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', hour12: true }).split(' ');
  return { t, ap };
};
const clock = (iso: string) => { const { t, ap } = timeParts(parseUtc(iso)); return `${t} ${ap}`; };
const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();

function when(d: Date): string {
  const date = d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
  if (+d > Date.now()) return `Class on ${date}`;
  return `${date} · ${ago(d)}`;
}

function ago(d: Date): string {
  const mins = Math.max(0, Math.round((Date.now() - +d) / 60000));
  if (mins < 60) return `${mins || 1} min ago`;
  const h = Math.round(mins / 60);
  if (h < 24) return `${h} hour${h === 1 ? '' : 's'} ago`;
  const days = Math.round(h / 24);
  return `${days} day${days === 1 ? '' : 's'} ago`;
}

export default function Dashboard() {
  const { institute, instituteName } = useTeacherMode(); // institute teacher: assigned batches only, no fees
  const [batchCount, setBatchCount] = useState<number | null>(null);
  const [classes, setClasses] = useState<ClassSession[]>([]);
  const [loaded, setLoaded] = useState(false);
  // null = not loaded / could not load; the card then shows a dash instead of a made-up number.
  const [students, setStudents] = useState<{ batch_name?: string | null }[] | null>(null);
  const [teacherName, setTeacherName] = useState<string | null>(null);
  const [profileDone, setProfileDone] = useState(false);
  const [requests, setRequests] = useState<TeacherParentRequest[]>([]);
  const [reqLoaded, setReqLoaded] = useState(false);
  const le = useLoadErrors();
  const loadRequests = () => listParentRequests().then((r) => { setRequests(r); le.set('requests', false); }).catch(() => le.set('requests', true)).finally(() => setReqLoaded(true));
  // Ticks every 30 s so the greeting, "next class" and today's statuses follow the real clock.
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    let alive = true;
    const load = () => {
      listClasses().then((c) => { if (alive) { setClasses(c); le.set('classes', false); } }).catch(() => le.set('classes', true)).finally(() => alive && setLoaded(true));
      listStudents().then((s) => alive && setStudents(s)).catch(() => {});
      listBatches().then((b) => alive && setBatchCount(b.length)).catch(() => {});
      listParentRequests().then((r) => { if (alive) { setRequests(r); le.set('requests', false); } }).catch(() => le.set('requests', true)).finally(() => alive && setReqLoaded(true));
      getMyProfile()
        .then((p) => alive && setTeacherName((p.name || '').trim() || null))
        .catch(() => {}).finally(() => alive && setProfileDone(true));
    };
    load();
    const tick = setInterval(() => { setNow(new Date()); load(); }, 30000);
    const onVisible = () => { if (document.visibilityState === 'visible') { setNow(new Date()); load(); } };
    document.addEventListener('visibilitychange', onVisible);
    window.addEventListener('focus', onVisible);
    return () => { alive = false; clearInterval(tick); document.removeEventListener('visibilitychange', onVisible); window.removeEventListener('focus', onVisible); };
  }, [le.tick]);

  async function handleCancel(id: string) {
    const reason = prompt('Reason for cancelling? (optional)') || undefined;
    await cancelClass(id, reason);
    setClasses(await listClasses());
  }

    const byStart = classes.slice().sort((a, b) => +parseUtc(a.start_time) - +parseUtc(b.start_time));
  // Next class: first scheduled class that has not finished yet.
  const next = byStart.find((c) => c.status === 'scheduled' && +parseUtc(c.end_time || c.start_time) >= +now);
  const today = byStart.filter((c) => sameDay(parseUtc(c.start_time), now));
  const recent = byStart
    .filter((c) => (c.status === 'completed' || c.status === 'cancelled') )
    .reverse().slice(0, 4);
  const todayCount = today.filter((c) => c.status !== 'cancelled').length;
  const upcomingCount = byStart.filter((c) => c.status === 'scheduled' && +parseUtc(c.end_time || c.start_time) >= +now).length;
  const perBatch = new Map<string, number>();
  (students || []).forEach((st) => { const k = st.batch_name || 'No batch'; perBatch.set(k, (perBatch.get(k) || 0) + 1); });
  const bars = [...perBatch.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([name, count]) => ({ name, count }));
  const maxBar = Math.max(1, ...bars.map((b) => b.count));
  const newCount = requests.filter((r) => r.status === 'new').length;
  const ptmNew = requests.filter((r) => r.status === 'new' && r.kind === 'ptm').length;
  const liveNow = !!(next && +parseUtc(next.start_time) <= +now);
  const inMins = next ? Math.round((+parseUtc(next.start_time) - +now) / 60000) : 0;
  const startsIn = inMins <= 0 ? '' : inMins < 60 ? `in ${inMins} min` : inMins < 1440 ? `in ${Math.floor(inMins / 60)} h ${inMins % 60} min` : `in ${Math.round(inMins / 1440)} day${Math.round(inMins / 1440) === 1 ? '' : 's'}`;
  const nextStart = next ? parseUtc(next.start_time) : null;
  const nextEnd = next?.end_time ? parseUtc(next.end_time) : null;

  const statusOf = (c: ClassSession): { label: string; cls: string } => {
    if (c.status === 'cancelled') return { label: 'Cancelled', cls: '' };
    if (c.status === 'completed') return { label: 'Completed', cls: 'done' };
    const s = +parseUtc(c.start_time), e = c.end_time ? +parseUtc(c.end_time) : s;
    if (s <= +now && +now <= e) return { label: 'Live', cls: 'live' };
    return s > +now ? { label: next?.id === c.id ? 'Upcoming' : 'Later', cls: next?.id === c.id ? 'live' : '' } : { label: 'Past', cls: '' };
  };

  return (
    <Layout>
      <div className="td">
        <section className="td-hero">
          <div className="td-hero-copy">
            <div className="td-eyebrow">{institute && instituteName ? instituteName : 'Your teaching workspace'}</div>
            <h1>{greeting(now)},<br />{profileDone ? `${teacherName || 'Teacher'}!` : '\u00a0'}</h1>
            <p>Here&apos;s your teaching overview for today.</p>
            <div className="td-rule" />
          </div>
          <Link to="/schedule" className="btn td-hero-cta">+ Schedule a class</Link>
          <div className="td-stamp">Teach · Inspire · Grow</div>
        </section>

        {institute && batchCount === 0 && (
          <section className="td-alert" role="status">
            <span><strong>No batches assigned to you yet.</strong> Ask your institute admin to assign you a batch - you will see only the students, classes and tests of the batches assigned to you.</span>
          </section>
        )}

        {newCount > 0 && (
          <a className="td-alert" href="#parent-inbox"><Icon name="mail" /><span><strong>{newCount} new parent {newCount === 1 ? 'request' : 'requests'}</strong>{ptmNew > 0 ? ` · ${ptmNew} PTM` : ''}. Tap to read and reply.</span><Icon name="arrow" /></a>
        )}

        <section className="td-metrics" aria-label="Teaching overview">
          <article className="td-metric"><div className="td-metric-icon"><Icon name="book" /></div><div><div className="td-metric-label">Total Classes</div><div className="td-metric-value">{loaded ? classes.length : '—'}</div></div></article>
          <article className="td-metric"><div className="td-metric-icon"><Icon name="students" /></div><div><div className="td-metric-label">Total Students</div><div className="td-metric-value">{students ? students.length : '—'}</div></div></article>
          <article className="td-metric"><div className="td-metric-icon"><Icon name="calendar" /></div><div><div className="td-metric-label">Classes Today</div><div className="td-metric-value">{loaded ? todayCount : '—'}</div></div></article>
          <article className="td-metric"><div className="td-metric-icon"><Icon name="check" /></div><div><div className="td-metric-label">Upcoming</div><div className="td-metric-value">{loaded ? upcomingCount : '—'}</div></div></article>
        </section>

        <section className="td-main">
          <article className="td-next">
            <div className="td-next-label"><span className="td-live" />{liveNow ? 'Class in progress' : 'Next Class'}{next && startsIn ? ` · ${startsIn}` : ''}</div>
            {next && nextStart ? (
              <>
                <div className="td-next-time">{timeParts(nextStart).t} <span>{timeParts(nextStart).ap}</span></div>
                <div className="td-next-name">{next.subject} · {next.batch_name}</div>
                <div className="td-next-meta">
                  <span>{nextStart.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</span>
                  {nextEnd && <span>{timeParts(nextStart).t} {timeParts(nextStart).ap} – {timeParts(nextEnd).t} {timeParts(nextEnd).ap}</span>}
                </div>
                <Link to="/attendance" className="td-next-btn">Take attendance <Icon name="arrow" /></Link>
              </>
            ) : (
              <>
                <div className="td-next-empty">{loaded ? 'Nothing scheduled ahead. Add your next class.' : <LoadingScreen inline messages={['Loading your timetable…']} />}</div>
                {loaded && <Link to="/schedule" className="td-next-btn">Schedule a class <Icon name="arrow" /></Link>}
              </>
            )}
          </article>

          <article className="td-panel td-quick">
            <h2>Quick Actions</h2>
            <div className="td-quick-grid">
              <Link to="/attendance" className="td-quick-action"><Icon name="userPlus" /><span>Take Attendance</span></Link>
              <Link to="/create-test" className="td-quick-action"><Icon name="testPlus" /><span>Create Test</span></Link>
              <Link to="/students" className="td-quick-action"><Icon name="students" /><span>Students</span></Link>
              <Link to="/schedule" className="td-quick-action"><Icon name="calPlus" /><span>Schedule Class</span></Link>
            </div>
          </article>
        </section>

        <section className="td-lower">
          <article className="td-panel">
            <div className="td-head"><h2>Today&apos;s Timetable</h2><a className="td-link" href="#all-classes">All classes →</a></div>
            {!loaded ? <><div className="td-skel" /><div className="td-skel" /></> : today.length === 0 ? (
              <p className="td-empty">No classes today.</p>
            ) : today.map((c) => {
              const st = statusOf(c);
              return (
                <div className={`td-row ${c.status === 'cancelled' ? 'is-cancelled' : ''}`} key={c.id}>
                  <span className="td-dot" />
                  <div>
                    <strong>{clock(c.start_time)}{c.end_time ? ` – ${clock(c.end_time)}` : ''}</strong>
                    <small>{c.subject} · {c.batch_name}</small>
                  </div>
                  <span className={`td-status ${st.cls}`}>{st.label}</span>
                </div>
              );
            })}
          </article>

          <article className="td-panel">
            <div className="td-head"><h2>Students by Batch</h2><Link className="td-link" to="/students">All students →</Link></div>
            <div className="td-legend"><span><i />Students enrolled</span></div>
            {bars.length === 0 ? (
              <p className="td-empty">Add students to a batch and your batches will chart here. Open Students for each student&apos;s attendance and results{institute ? '' : ' and fees'}.</p>
            ) : (
              <div className="td-chart" role="img" aria-label={`Students by batch: ${bars.map((b) => `${b.name} ${b.count}`).join(', ')}`}>
                {bars.map((b) => (
                  <div className="td-bar-col" key={b.name}>
                    <i className="td-bar" style={{ height: `${Math.max((b.count / maxBar) * 100, 6)}%` }}><span className="td-bar-val">{b.count}</span></i>
                    <span className="td-bar-label" title={b.name}>{b.name}</span>
                  </div>
                ))}
              </div>
            )}
          </article>

          <article className="td-panel">
            <div className="td-head"><h2>Recent Activity</h2></div>
            {!loaded ? <><div className="td-skel" /><div className="td-skel" /></> : recent.length === 0 ? (
              <p className="td-empty">Completed and cancelled classes will show up here.</p>
            ) : recent.map((c) => (
              <div className="td-activity" key={c.id}>
                <div className="td-activity-icon"><Icon name={c.status === 'cancelled' ? 'x' : 'tick'} /></div>
                <div className="td-activity-text">
                  {c.status === 'cancelled' ? 'Cancelled' : 'Completed'}: {c.subject} · {c.batch_name}
                  <small>{when(parseUtc(c.start_time))}</small>
                </div>
              </div>
            ))}
          </article>
        </section>

        <ParentInbox requests={requests} loaded={reqLoaded} reload={loadRequests} loadFailed={!!le.failed.requests} />
        <TeacherMessages />

        <div className="section-heading td-all" id="all-classes"><div><span className="eyebrow">YOUR TIMETABLE</span><h2>All classes</h2></div></div>

        {!loaded ? (
          <ListSkeleton />
        ) : classes.length === 0 && le.failed.classes ? (
          <ErrorState message="Could not load your classes." onRetry={le.retry} />
        ) : classes.length === 0 ? (
          <EmptyState title="No classes scheduled yet" hint="Schedule one and your students will see it on their dashboard.">
            <Link to="/schedule" className="btn btn-sm">+ Schedule a class</Link>
          </EmptyState>
        ) : (
          classes
            .slice()
            .sort((a, b) => +parseUtc(b.start_time) - +parseUtc(a.start_time))
            .map((c) => (
              <div className="card row class-session-card" key={c.id}>
                <div>
                  <div>{c.subject} — {c.batch_name}</div>
                  <p style={{ margin: '2px 0 0' }}>{parseUtc(c.start_time).toLocaleString()}</p>
                </div>
                <div className="hstack">
                  <span className={`badge ${c.status === 'cancelled' ? 'badge-danger' : c.status === 'completed' ? 'badge-muted' : ''}`}>
                    {c.status}
                  </span>
                  {c.status === 'scheduled' && (
                    <button className="btn-ghost btn-sm" onClick={() => handleCancel(c.id)}>Cancel</button>
                  )}
                </div>
              </div>
            ))
        )}
      </div>
    </Layout>
  );
}
