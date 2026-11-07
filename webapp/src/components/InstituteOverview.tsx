import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getInstituteOverview, InstituteOverview as Overview, InstituteOverviewMonth } from '../api/client';
import { Icon, IconName } from './icons';
import { inrPaise, parseUtc } from '../lib/money';
import './teacher-dash.css';
import './institute-dash.css';

const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monthLabel = (ym: string) => MON[Number(ym.slice(5, 7)) - 1] || ym;
const ACT_ICON: Record<string, IconName> = { student: 'userPlus', fee: 'fees', notice: 'bell', attendance: 'check' };

/** Compact rupee amount for the metric card: 480000 paise -> ₹4.8K, 48,00,000 -> ₹48K, 4.8 lakh -> ₹4.8L. */
function inrShort(paise: number): string {
  const r = paise / 100;
  if (r >= 10000000) return `₹${+(r / 10000000).toFixed(2)}Cr`;
  if (r >= 100000) return `₹${+(r / 100000).toFixed(2)}L`;
  if (r >= 1000) return `₹${+(r / 1000).toFixed(1)}K`;
  return `₹${Math.round(r)}`;
}

function ago(d: Date): string {
  const mins = Math.max(0, Math.round((Date.now() - +d) / 60000));
  if (mins < 60) return `${mins || 1} min ago`;
  const h = Math.round(mins / 60);
  if (h < 24) return `${h} hour${h === 1 ? '' : 's'} ago`;
  const days = Math.round(h / 24);
  return `${days} day${days === 1 ? '' : 's'} ago`;
}

function clock(d: Date) {
  return d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', hour12: true });
}

function dayWord(d: Date) {
  const t = new Date();
  const tom = new Date(); tom.setDate(t.getDate() + 1);
  if (d.toDateString() === t.toDateString()) return 'Today';
  if (d.toDateString() === tom.toDateString()) return 'Tomorrow';
  return d.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' });
}

/** Two-series line chart. A month with no data is a GAP in the line, never a zero. */
function TrendChart({ trend }: { trend: InstituteOverviewMonth[] }) {
  const W = 560, H = 180, L = 40, R = 10, T = 12, B = 168;
  const x = (i: number) => L + ((W - L - R) * i) / Math.max(1, trend.length - 1);
  const y = (v: number) => B - ((B - T) * Math.max(0, Math.min(100, v))) / 100;
  const path = (key: 'attendance_pct' | 'test_avg_pct') => {
    let d = '', pen = false;
    trend.forEach((m, i) => {
      const v = m[key];
      if (v == null) { pen = false; return; }
      d += `${pen ? 'L' : 'M'}${x(i)} ${y(v)} `;
      pen = true;
    });
    return d.trim();
  };
  const dots = (key: 'attendance_pct' | 'test_avg_pct', cls: string) =>
    trend.map((m, i) => m[key] == null ? null : (
      <circle key={`${key}${i}`} className={cls} cx={x(i)} cy={y(m[key] as number)} r="3.2"><title>{`${monthLabel(m.month)}: ${m[key]}%`}</title></circle>
    ));
  const summary = trend.map((m) => `${monthLabel(m.month)} attendance ${m.attendance_pct ?? 'no data'}, tests ${m.test_avg_pct ?? 'no data'}`).join('; ');
  return (
    <svg className="id-chart" viewBox={`0 0 ${W} ${H + 12}`} role="img" aria-label={`Attendance and test average by month. ${summary}`}>
      {[0, 25, 50, 75, 100].map((g) => (
        <g key={g}><path className="id-grid" d={`M${L} ${y(g)}H${W - R}`} /><text x="2" y={y(g) + 4}>{g}%</text></g>
      ))}
      {trend.map((m, i) => <text key={m.month} x={x(i)} y={H + 8} textAnchor="middle">{monthLabel(m.month)}</text>)}
      <path className="id-line a" d={path('attendance_pct')} />
      <path className="id-line b" d={path('test_avg_pct')} />
      {dots('attendance_pct', 'id-dot a')}
      {dots('test_avg_pct', 'id-dot b')}
    </svg>
  );
}

export default function InstituteOverview({ instituteName }: { instituteName: string | null }) {
  const [data, setData] = useState<Overview | null>(null);
  const [failed, setFailed] = useState(false);

  // Loads once, then refreshes every 60 s and when the tab regains focus, like the other dashboards.
  useEffect(() => {
    let alive = true;
    const load = () => getInstituteOverview().then((d) => { if (alive) { setData(d); setFailed(false); } }).catch(() => { if (alive) setFailed(true); });
    load();
    const tick = setInterval(load, 60000);
    const onVisible = () => { if (document.visibilityState === 'visible') load(); };
    document.addEventListener('visibilitychange', onVisible);
    window.addEventListener('focus', onVisible);
    return () => { alive = false; clearInterval(tick); document.removeEventListener('visibilitychange', onVisible); window.removeEventListener('focus', onVisible); };
  }, []);

  const dash = (n: number | undefined) => (data ? String(n) : '—');
  const hasTrend = !!data && data.trend.some((m) => m.attendance_pct != null || m.test_avg_pct != null);
  const maxBar = Math.max(1, ...(data?.batch_breakdown.map((b) => b.students) || [1]));

  return (
    <div className="td">
      <section className="td-hero">
        <div className="td-hero-copy">
          <div className="td-eyebrow">Institute control room</div>
          <h1>Welcome back,<br />{instituteName || '\u00a0'}</h1>
          <p>Here&apos;s what&apos;s happening at your institute today.</p>
          <div className="td-rule" />
        </div>
        <Link to="/institute/students" className="btn td-hero-cta">+ Add student</Link>
        <div className="td-stamp">Manage · Teach · Grow</div>
      </section>

      {failed && <p className="td-note-err" role="alert">Could not load the latest numbers. Showing what we have; it retries automatically.</p>}

      <section className="td-metrics id-metrics" aria-label="Institute overview">
        <article className="td-metric"><div className="td-metric-icon"><Icon name="students" /></div><div><div className="td-metric-label">Total Students</div><div className="td-metric-value">{dash(data?.students)}</div></div></article>
        <article className="td-metric"><div className="td-metric-icon"><Icon name="user" /></div><div><div className="td-metric-label">Total Teachers</div><div className="td-metric-value">{dash(data?.teachers)}</div></div></article>
        <article className="td-metric"><div className="td-metric-icon"><Icon name="book" /></div><div><div className="td-metric-label">Batches</div><div className="td-metric-value">{dash(data?.batches)}</div></div></article>
        <article className="td-metric" title={data ? `${inrPaise(data.fees_collected_ytd_paise)} received since 1 January` : undefined}>
          <div className="td-metric-icon"><Icon name="fees" /></div>
          <div><div className="td-metric-label">Fees Collected (YTD)</div><div className="td-metric-value">{data ? inrShort(data.fees_collected_ytd_paise) : '—'}</div>
            {data && data.fees_pending_paise > 0 && <div className="td-metric-sub">{inrShort(data.fees_pending_paise)} pending{data.overdue_fees > 0 ? ` · ${data.overdue_fees} overdue` : ''}</div>}
          </div>
        </article>
      </section>

      <section className="id-main">
        <article className="td-panel">
          <div className="td-head"><h2>Institute performance</h2><span className="id-sub">Last 6 months</span></div>
          <div className="td-legend"><span><i />Attendance %</span><span><i className="dark" />Average test score %</span></div>
          {!data ? <div className="td-skel" /> : hasTrend ? <TrendChart trend={data.trend} /> : (
            <p className="td-empty">Mark attendance and grade a test and the trend appears here. Months without data are left blank, never shown as zero.</p>
          )}
        </article>

        <article className="td-panel">
          <div className="td-head"><h2>Upcoming classes</h2><span className="id-sub">Next 4</span></div>
          {!data ? <><div className="td-skel" /><div className="td-skel" /></> : data.upcoming_classes.length === 0 ? (
            <p className="td-empty">Nothing scheduled ahead. Teachers schedule classes from their own dashboard.</p>
          ) : data.upcoming_classes.map((c) => {
            const s = parseUtc(c.start_time), e = parseUtc(c.end_time);
            return (
              <div className="td-row" key={c.id}>
                <span className="td-dot" />
                <div><strong>{c.subject} · {c.batch_name}</strong><small>{dayWord(s)} · {clock(s)} – {clock(e)}</small></div>
                <span className={`td-status ${c.is_live ? 'live' : ''}`}>{c.is_live ? 'Live' : 'Upcoming'}</span>
              </div>
            );
          })}
        </article>
      </section>

      <section className="td-lower">
        <article className="td-panel">
          <div className="td-head"><h2>Recent activity</h2></div>
          {!data ? <><div className="td-skel" /><div className="td-skel" /></> : data.recent_activity.length === 0 ? (
            <p className="td-empty">New students, fee payments, notices and attendance will show up here.</p>
          ) : data.recent_activity.map((a, i) => (
            <div className="td-activity" key={`${a.kind}${a.at}${i}`}>
              <div className="td-activity-icon"><Icon name={ACT_ICON[a.kind] || 'tick'} /></div>
              <div className="td-activity-text">{a.text}<small>{ago(parseUtc(a.at))}</small></div>
            </div>
          ))}
        </article>

        <article className="td-panel">
          <div className="td-head"><h2>Students by batch</h2><Link className="td-link" to={{ pathname: '/institute', hash: '#batches' }}>All batches →</Link></div>
          <div className="td-legend"><span><i />Students enrolled</span></div>
          {!data ? <div className="td-skel" /> : data.batch_breakdown.length === 0 ? (
            <p className="td-empty">Create a batch and add students to it and it will chart here.</p>
          ) : (
            <div className="td-chart" role="img" aria-label={`Students by batch: ${data.batch_breakdown.map((b) => `${b.name} ${b.students}`).join(', ')}`}>
              {data.batch_breakdown.map((b) => (
                <div className="td-bar-col" key={b.name}>
                  <i className="td-bar" style={{ height: `${Math.max((b.students / maxBar) * 100, 6)}%` }}><span className="td-bar-val">{b.students}</span></i>
                  <span className="td-bar-label" title={b.name}>{b.name}</span>
                </div>
              ))}
            </div>
          )}
          {data && data.unassigned_students > 0 && <p className="id-note">{data.unassigned_students} student{data.unassigned_students === 1 ? '' : 's'} not in any batch yet.</p>}
        </article>

        <article className="td-panel td-quick">
          <h2>Quick actions</h2>
          <div className="td-quick-grid">
            <Link to="/institute/students" className="td-quick-action"><Icon name="userPlus" /><span>Add Student</span></Link>
            <Link to={{ pathname: '/institute', hash: '#add-teacher' }} className="td-quick-action"><Icon name="user" /><span>Add Teacher</span></Link>
            <Link to={{ pathname: '/institute', hash: '#batches' }} className="td-quick-action"><Icon name="book" /><span>Create Batch</span></Link>
            <Link to="/billing" className="td-quick-action"><Icon name="fees" /><span>Plan &amp; Billing</span></Link>
          </div>
        </article>
      </section>
    </div>
  );
}
