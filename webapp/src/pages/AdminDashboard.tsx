import { useEffect, useState } from 'react';
import LoadingScreen from '../components/LoadingScreen';
import {
  AdminAccount, AdminMoney, AdminStats, AdminStatusFilter,
  AdminInstituteRow, AdminFreelancerRow, listAdminInstitutes, listAdminFreelancers,
  getAdminStats, listAdminAccounts, extendGrace, banAccount, liftBan, logout,
  setInstitutePhoneAlerts, setFreelancerPhoneAlerts, AdminSubInfo, AdminStudentFees,
} from '../api/client';
import ThemeToggle from '../components/ThemeToggle';
import { parseUtc } from '../lib/money';
import { errText } from '../lib/errors';

const FILTERS: AdminStatusFilter[] = ['all', 'active', 'grace', 'banned', 'trial'];

const inr = (paise: number) =>
  '₹' + (paise / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const when = (iso: string | null) => (iso ? parseUtc(iso).toLocaleString() : '-');
function Tile({ label, value, sub, foot }: { label: string; value: string; sub?: string; foot?: string }) {
  return (
    <div className="card stack" style={{ flex: '1 1 160px', minWidth: 160 }}>
      <span style={{ fontSize: 12, color: 'var(--muted)' }}>{label}</span>
      <strong style={{ fontSize: 24 }}>{value}</strong>
      {sub && <span style={{ fontSize: 12, color: 'var(--muted)' }}>{sub}</span>}
      {foot && <span style={{ fontSize: 11, color: 'var(--muted)' }}>{foot}</span>}
    </div>
  );
}

const moneyTile = (label: string, m: AdminMoney) =>
  <Tile label={label} value={inr(m.base_paise)} sub={`+ ${inr(m.gst_paise)} GST`} />;

const planLabel = (p: string) => p.charAt(0).toUpperCase() + p.slice(1);

/** C11: this account's subscription to us. No row = free plan, said plainly rather than left blank. */
function SubCell({ sub }: { sub: AdminSubInfo | null }) {
  if (!sub) return <span style={{ color: 'var(--muted)' }}>Free (no subscription)</span>;
  const note = sub.admin_banned ? 'Banned by admin'
    : sub.cancel_at_period_end ? `Cancels ${sub.current_period_end ? parseUtc(sub.current_period_end).toLocaleDateString() : 'at period end'}`
    : sub.current_period_end
      ? `${parseUtc(sub.current_period_end).getTime() < Date.now() ? 'Period ended' : sub.status === 'trialing' ? 'Trial ends' : 'Renews'} ${parseUtc(sub.current_period_end).toLocaleDateString()}`
      : '';
  return (
    <div>
      <strong>{planLabel(sub.plan)}</strong>{sub.billing_cycle ? ` · ${sub.billing_cycle}` : ''}{' '}
      <span className="badge">{sub.status.replace('_', ' ')}</span>
      {note && <div style={{ fontSize: 12, color: 'var(--muted)' }}>{note}</div>}
    </div>
  );
}

/** C11: lifetime invoices paid to us, and the student-fee position of this account's students. */
const PaidCell = ({ m }: { m: AdminMoney }) => (
  <div style={{ whiteSpace: 'nowrap' }}>{inr(m.base_paise)}<div style={{ fontSize: 12, color: 'var(--muted)' }}>+ {inr(m.gst_paise)} GST</div></div>
);
const FeesCell = ({ f }: { f: AdminStudentFees }) => (
  f.billed_paise === 0 && f.collected_paise === 0 ? <span style={{ color: 'var(--muted)' }}>No fees yet</span> : (
    <div>
      <div style={{ whiteSpace: 'nowrap' }}>{inr(f.collected_paise)} <span style={{ fontSize: 12, color: 'var(--muted)' }}>of {inr(f.billed_paise)}</span></div>
      <div style={{ fontSize: 12, color: 'var(--muted)' }}>
        <span style={{ whiteSpace: 'nowrap' }}>{inr(f.outstanding_paise)} owed</span> · {f.unpaid_count} unpaid{f.overdue_count > 0 && <> <span className="badge badge-flag">{f.overdue_count} overdue</span></>}
      </div>
    </div>
  )
);

/** On/Off for WhatsApp / SMS on IMPORTANT notices and parent messages. It costs money per message, so it is
 *  the platform admin's switch only and starts OFF. */
function PhoneAlertsToggle({ enabled, name, save }: { enabled: boolean; name: string; save: (next: boolean) => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  async function flip() {
    const next = !enabled;
    const ok = window.confirm(next
      ? `Switch phone messages ON for ${name}? Important notices will be sent to students' and parents' phones and count towards their message quota.`
      : `Switch phone messages OFF for ${name}? Important notices will show in the app only.`);
    if (!ok || busy) return;
    setBusy(true);
    try { await save(next); } finally { setBusy(false); }
  }
  return (
    <div className="hstack">
      <span className={`badge ${enabled ? '' : 'badge-muted'}`}>{enabled ? 'On' : 'Off'}</span>
      <button type="button" className="btn-ghost btn-sm" disabled={busy} aria-label={`Turn phone messages ${enabled ? 'off' : 'on'} for ${name}`} onClick={flip}>{enabled ? 'Turn off' : 'Turn on'}</button>
    </div>
  );
}

/** Read-only directory (roles plan step 4): who is on the platform and how many students each has. */
function Directory() {
  const [q, setQ] = useState('');
  const [insts, setInsts] = useState<AdminInstituteRow[] | null>(null);
  const [free, setFree] = useState<AdminFreelancerRow[] | null>(null);
  const [err, setErr] = useState('');

  useEffect(() => {
    let alive = true;
    const t = setTimeout(() => {
      setErr('');
      listAdminInstitutes(q).then((d) => alive && setInsts(d)).catch((e) => alive && setErr(errText(e, 'Something went wrong')));
      listAdminFreelancers(q).then((d) => alive && setFree(d)).catch((e) => alive && setErr(errText(e, 'Something went wrong')));
    }, q ? 250 : 0);
    return () => { alive = false; clearTimeout(t); };
  }, [q]);

  return (
    <section style={{ marginTop: 28 }} aria-label="Directory">
      <div className="hstack" style={{ justifyContent: 'space-between', marginBottom: 8 }}>
        <h2>Institutes and freelance teachers</h2>
        <input type="search" aria-label="Search by name or phone" placeholder="Search name or phone" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {err && <p className="error">{err}</p>}

      <h3>Institutes{insts && ` (${insts.length})`}</h3>
      <div style={{ overflowX: 'auto' }}>
        <table>
          <thead><tr><th>Institute</th><th>Students</th><th>Teachers</th><th>Subscription</th><th>Paid to Wandor</th><th>Student fees</th><th>Phone messages</th></tr></thead>
          <tbody>
            {insts === null && <tr><td colSpan={7} className="empty"><LoadingScreen inline messages={['Loading institutes…']} /></td></tr>}
            {insts?.length === 0 && <tr><td colSpan={7} className="empty">No institutes.</td></tr>}
            {insts?.map((i) => (
              <tr key={i.id}>
                <td>{i.name}<br /><span style={{ fontSize: 12, color: 'var(--muted)' }}>{i.owner_phone}</span></td>
                <td>{i.student_count}</td>
                <td>
                  {i.teacher_count === 0 ? '0' : (
                    <details>
                      <summary>{i.teacher_count} {i.teacher_count === 1 ? 'teacher' : 'teachers'}</summary>
                      <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>
                        {i.teachers.map((t) => (
                          <li key={t.id}>
                            {t.name} <span style={{ fontSize: 12, color: 'var(--muted)' }}>{t.phone}</span>
                            <br /><span style={{ fontSize: 12 }}>{t.batches.length ? t.batches.join(', ') : 'No batches assigned'}</span>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </td>
                <td><SubCell sub={i.subscription} /></td>
                <td><PaidCell m={i.paid_to_wandor} /></td>
                <td><FeesCell f={i.student_fees} /></td>
                <td><PhoneAlertsToggle enabled={i.phone_alerts_enabled} name={i.name} save={async (next) => {
                  try { const v = await setInstitutePhoneAlerts(i.id, next); setInsts((prev) => prev && prev.map((r) => r.id === i.id ? { ...r, phone_alerts_enabled: v } : r)); setErr(''); }
                  catch (e) { setErr(errText(e, 'Something went wrong')); }
                }} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3 style={{ marginTop: 20 }}>Freelance teachers{free && ` (${free.length})`}</h3>
      <div style={{ overflowX: 'auto' }}>
        <table>
          <thead><tr><th>Teacher</th><th>Students</th><th>Subscription</th><th>Paid to Wandor</th><th>Student fees</th><th>Phone messages</th></tr></thead>
          <tbody>
            {free === null && <tr><td colSpan={6} className="empty"><LoadingScreen inline messages={['Loading teachers…']} /></td></tr>}
            {free?.length === 0 && <tr><td colSpan={6} className="empty">No freelance teachers.</td></tr>}
            {free?.map((t) => (
              <tr key={t.id}>
                <td>{t.name}<br /><span style={{ fontSize: 12, color: 'var(--muted)' }}>{t.phone}</span></td>
                <td>{t.student_count}</td>
                <td><SubCell sub={t.subscription} /></td>
                <td><PaidCell m={t.paid_to_wandor} /></td>
                <td><FeesCell f={t.student_fees} /></td>
                <td><PhoneAlertsToggle enabled={t.phone_alerts_enabled} name={t.name} save={async (next) => {
                  try { const v = await setFreelancerPhoneAlerts(t.id, next); setFree((prev) => prev && prev.map((r) => r.id === t.id ? { ...r, phone_alerts_enabled: v } : r)); setErr(''); }
                  catch (e) { setErr(errText(e, 'Something went wrong')); }
                }} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function AdminDashboard() {
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [accounts, setAccounts] = useState<AdminAccount[]>([]);
  const [filter, setFilter] = useState<AdminStatusFilter>('all');
  const [error, setError] = useState('');
  const [graceFor, setGraceFor] = useState<string | null>(null);
  const [graceUntil, setGraceUntil] = useState('');
  const [graceNote, setGraceNote] = useState('');

  function refresh() {
    setError('');
    getAdminStats().then(setStats).catch((e) => setError(errText(e, 'Something went wrong')));
    listAdminAccounts(filter).then(setAccounts).catch((e) => setError(errText(e, 'Something went wrong')));
  }
  useEffect(refresh, [filter]);

  async function run(action: () => Promise<unknown>) {
    setError('');
    try {
      await action();
      setGraceFor(null);
      refresh();
    } catch (e) {
      setError(errText(e, 'Something went wrong'));
    }
  }

  function handleBan(a: AdminAccount) {
    const reason = window.prompt(`Reason for banning ${a.name}?`);
    if (reason && reason.trim()) run(() => banAccount(a.subscription_id, reason.trim()));
  }

  function handleExtend(e: React.FormEvent, a: AdminAccount) {
    e.preventDefault();
    if (!graceUntil) return setError('Pick a date and time');
    run(() => extendGrace(a.subscription_id, new Date(graceUntil).toISOString(), graceNote.trim() || undefined));
  }

  const manual = (a: AdminAccount) => a.admin_banned;
  const canExtend = (a: AdminAccount) =>
    !manual(a) && (a.access_state === 'grace' || (a.access_state === 'banned' && a.access_reason === 'payment'));

  return (
    <div className="page">
      <div className="hstack" style={{ justifyContent: 'space-between' }}>
        <h1>Platform admin</h1>
        <div className="hstack">
          <ThemeToggle />
          <button className="btn-ghost btn-sm" onClick={() => { logout(); window.location.href = '/admin-login'; }}>Log out</button>
        </div>
      </div>

      {stats && (
        <div className="hstack" style={{ alignItems: 'stretch', marginBottom: 16 }}>
          <Tile label="Paying accounts" value={String(stats.paying_accounts)} />
          <Tile label="Total users" value={String(stats.total_users)} />
          <Tile label="Users gained this week" value={String(stats.users_gained_week)} foot="Parents are not counted." />
          {moneyTile('Revenue, all time', stats.revenue.total)}
          {moneyTile('Revenue, this week', stats.revenue.week)}
          {moneyTile('Revenue, this month', stats.revenue.month)}
        </div>
      )}

      <div className="hstack" style={{ marginBottom: 8 }}>
        <label htmlFor="status-filter">Status</label>
        <select id="status-filter" value={filter} onChange={(e) => setFilter(e.target.value as AdminStatusFilter)}>
          {FILTERS.map((f) => <option key={f} value={f}>{f}</option>)}
        </select>
      </div>
      {error && <p className="error">{error}</p>}

      <div style={{ overflowX: 'auto' }}>
        <table>
          <thead>
            <tr>
              <th>Name</th><th>Kind</th><th>Plan</th><th>Status</th><th>Period end</th><th>Ban date</th><th>Paying</th><th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {accounts.length === 0 && <tr><td colSpan={8} className="empty">No accounts.</td></tr>}
            {accounts.map((a) => (
              <tr key={a.subscription_id}>
                <td>{a.name}<br /><span style={{ fontSize: 12, color: 'var(--muted)' }}>{a.phone}</span></td>
                <td>{a.kind}</td>
                <td>{a.plan}</td>
                <td>
                  <span className={`badge ${a.access_state === 'banned' ? 'badge-danger' : a.access_state === 'grace' ? 'badge-flag' : ''}`}>
                    {a.access_state}
                  </span>
                  {a.access_reason === 'admin' && <span className="badge badge-muted" title={a.admin_ban_reason ?? ''} style={{ marginLeft: 4 }}>manual</span>}
                </td>
                <td>{when(a.current_period_end)}</td>
                <td>{when(a.ban_at)}</td>
                <td>{a.is_paying ? <span className="badge">paying</span> : '-'}</td>
                <td>
                  <div className="hstack">
                    {canExtend(a) && graceFor !== a.subscription_id && (
                      <button className="btn-ghost btn-sm" onClick={() => { setGraceFor(a.subscription_id); setGraceUntil(''); setGraceNote(''); }}>Extend grace</button>
                    )}
                    {!manual(a) && <button className="btn-ghost btn-sm" onClick={() => handleBan(a)}>Ban</button>}
                    {manual(a) && <button className="btn-ghost btn-sm" onClick={() => run(() => liftBan(a.subscription_id))}>Lift ban</button>}
                  </div>
                  {graceFor === a.subscription_id && (
                    <form className="stack" style={{ marginTop: 6 }} onSubmit={(e) => handleExtend(e, a)}>
                      <input type="datetime-local" aria-label="Grace until" value={graceUntil} onChange={(e) => setGraceUntil(e.target.value)} />
                      <input placeholder="Note (optional)" maxLength={300} value={graceNote} onChange={(e) => setGraceNote(e.target.value)} />
                      <div className="hstack">
                        <button type="submit" className="btn-sm">Save</button>
                        <button type="button" className="btn-ghost btn-sm" onClick={() => setGraceFor(null)}>Cancel</button>
                      </div>
                    </form>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Directory />
    </div>
  );
}
