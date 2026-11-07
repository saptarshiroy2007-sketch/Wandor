import { Fragment, useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import {
  InstituteClassRow, InstituteClassAttendance, InstituteTestRow, BatchOut, ClassStatusFilter,
  listInstituteClasses, cancelInstituteClass, rescheduleInstituteClass, getInstituteClassAttendance,
  listInstituteTests, deleteInstituteTest, listInstituteBatches, listInstituteTeachers, createInstituteClass,
} from '../api/client';
import Layout from '../components/Layout';
import { parseUtc } from '../lib/money';
import '../components/institute-dash.css';
import { errText } from '../lib/errors';
import { ErrorState } from '../components/ListState';

const when = (iso: string) => parseUtc(iso).toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
const timeOnly = (iso: string) => parseUtc(iso).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
/** ISO instant -> the value a <input type="datetime-local"> wants (browser-local, no zone). */
const toLocalInput = (iso: string) => {
  const d = parseUtc(iso);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
};

const pad2 = (n: number) => String(n).padStart(2, '0');
const ymd = (d: Date) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
/** Monday of the week containing `d`, at local midnight. */
const mondayOf = (d: Date) => { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate()); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
const addDays = (d: Date, n: number) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };

const STATUS_LABEL: Record<ClassStatusFilter, string> = { scheduled: 'Upcoming', completed: 'Done', cancelled: 'Cancelled' };
const MARK_LABEL = { present: 'Present', late: 'Late', absent: 'Absent', unmarked: 'Not marked' } as const;

/** Institute admin: every class of the institute (cancel / move / who attended) and every test (delete). */
export default function InstituteClasses() {
  const loc = useLocation();

  // ---------------- timetable ----------------
  const [view, setView] = useState<'week' | 'list'>('week');
  const [weekStart, setWeekStart] = useState(() => mondayOf(new Date()));
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [batchId, setBatchId] = useState('');
  const [teacherId, setTeacherId] = useState('');
  const [status, setStatus] = useState<'' | ClassStatusFilter>('');
  const [batches, setBatches] = useState<BatchOut[]>([]);
  const [teachers, setTeachers] = useState<{ id: string; name: string; batches?: { id: string; name: string }[] }[]>([]);
  const [rows, setRows] = useState<InstituteClassRow[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [err, setErr] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState<string | null>(null);

  const [attFor, setAttFor] = useState<string | null>(null);
  const [att, setAtt] = useState<InstituteClassAttendance | null>(null);
  const [attErr, setAttErr] = useState('');
  const [moveFor, setMoveFor] = useState<string | null>(null);
  const [mStart, setMStart] = useState('');
  const [mEnd, setMEnd] = useState('');
  const [mReason, setMReason] = useState('');
  const [cancelFor, setCancelFor] = useState<string | null>(null);
  const [cReason, setCReason] = useState('');

  // The batch / teacher filters. If they fail to load the dropdowns would silently offer only "All", so say so.
  const [filtersFailed, setFiltersFailed] = useState(false);
  const [filtersTick, setFiltersTick] = useState(0);
  useEffect(() => {
    let failed = 0;
    const done = () => setFiltersFailed(failed > 0);
    Promise.allSettled([
      listInstituteBatches().then(setBatches),
      listInstituteTeachers().then((t: { id: string; name: string; batches?: { id: string; name: string }[] }[]) => setTeachers(t)),
    ]).then((rs) => { failed = rs.filter((r) => r.status === 'rejected').length; done(); });
  }, [filtersTick]);

  // The week grid asks for exactly Monday..Sunday; the list keeps the free date range.
  const qFrom = view === 'week' ? ymd(weekStart) : from;
  const qTo = view === 'week' ? ymd(addDays(weekStart, 6)) : to;
  function load() {
    listInstituteClasses({ date_from: qFrom, date_to: qTo, batch_id: batchId, teacher_id: teacherId, status: status || undefined })
      .then((r) => { setRows(r); setErr(''); })
      .catch((e) => setErr(errText(e, 'Could not load the timetable.')))
      .finally(() => setLoaded(true));
  }
  useEffect(load, [qFrom, qTo, batchId, teacherId, status]);

  function patchRow(r: InstituteClassRow) { setRows((prev) => prev.map((x) => (x.id === r.id ? r : x))); }

  async function openAttendance(id: string) {
    if (attFor === id) { setAttFor(null); return; }
    setAttFor(id); setAtt(null); setAttErr(''); setMoveFor(null); setCancelFor(null);
    try { setAtt(await getInstituteClassAttendance(id)); } catch (e) { setAttErr(errText(e, 'Could not load attendance.')); }
  }
  function openMove(c: InstituteClassRow) {
    setMoveFor(c.id); setMStart(toLocalInput(c.start_time)); setMEnd(toLocalInput(c.end_time)); setMReason('');
    setAttFor(null); setCancelFor(null); setErr('');
  }
  async function saveMove(c: InstituteClassRow) {
    if (!mStart || !mEnd) { setErr('Pick a start and an end time.'); return; }
    setBusy(c.id); setErr(''); setNotice('');
    try {
      patchRow(await rescheduleInstituteClass(c.id, { start_time: new Date(mStart).toISOString(), end_time: new Date(mEnd).toISOString(), reason: mReason.trim() }));
      setMoveFor(null);
      setNotice(`${c.subject} (${c.batch_name}) moved. The batch has been told the old and the new time.`);
      load();
    } catch (e) { setErr(errText(e, 'Could not move that class.')); }
    finally { setBusy(null); }
  }
  async function doCancel(c: InstituteClassRow) {
    setBusy(c.id); setErr(''); setNotice('');
    try {
      patchRow(await cancelInstituteClass(c.id, cReason.trim()));
      setCancelFor(null); setCReason('');
      setNotice(`${c.subject} (${c.batch_name}) cancelled. Students, parents and the class's teacher have been told.`);
    } catch (e) { setErr(errText(e, 'Could not cancel that class.')); }
    finally { setBusy(null); }
  }

  // ---------------- schedule a class (audit item 8) ----------------
  const [schedOpen, setSchedOpen] = useState(false);
  const [sBatch, setSBatch] = useState('');
  const [sTeacher, setSTeacher] = useState('');
  const [sSubject, setSSubject] = useState('');
  const [sStart, setSStart] = useState('');
  const [sEnd, setSEnd] = useState('');
  const [sErr, setSErr] = useState('');
  const [sBusy, setSBusy] = useState(false);
  // Only teachers assigned to the chosen batch can take the class; the server enforces it too.
  const teachersForBatch = teachers.filter((t) => !sBatch || (t.batches ?? []).some((b) => b.id === sBatch));
  function pickBatch(id: string) { setSBatch(id); setSTeacher(''); }
  async function saveSchedule(e: React.FormEvent) {
    e.preventDefault();
    if (sBusy) return;
    if (!sBatch || !sSubject.trim() || !sStart || !sEnd) { setSErr('Choose a batch, a subject, a start and an end time.'); return; }
    if (new Date(sEnd) <= new Date(sStart)) { setSErr('The end time must be after the start time.'); return; }
    setSBusy(true); setSErr(''); setNotice('');
    try {
      const row = await createInstituteClass({ batch_id: sBatch, subject: sSubject.trim(), start_time: new Date(sStart).toISOString(), end_time: new Date(sEnd).toISOString(), teacher_id: sTeacher || null });
      setNotice(`${row.subject} (${row.batch_name}) scheduled for ${when(row.start_time)}. The batch's students and parents have been told.`);
      setSchedOpen(false); setSSubject(''); setSStart(''); setSEnd('');
      if (view === 'week') setWeekStart(mondayOf(parseUtc(row.start_time)));   // jump to the week it landed in
      load();
    } catch (e2) { setSErr(errText(e2, 'Could not schedule that class.')); }
    finally { setSBusy(false); }
  }

  // ---------------- tests ----------------
  const [tests, setTests] = useState<InstituteTestRow[]>([]);
  const [testsLoaded, setTestsLoaded] = useState(false);
  const [testErr, setTestErr] = useState('');
  const [testsFailed, setTestsFailed] = useState(false);
  const [testsTick, setTestsTick] = useState(0);
  const [delFor, setDelFor] = useState<string | null>(null);
  const [delAttempts, setDelAttempts] = useState(0);   // > 0 = the server said students have attempts: second, explicit confirm
  const [testNotice, setTestNotice] = useState('');
  useEffect(() => {
    listInstituteTests().then((t) => { setTests(t); setTestsFailed(false); setTestErr(''); })
      .catch((e) => { setTestsFailed(true); setTestErr(errText(e, 'Could not load tests.')); })
      .finally(() => setTestsLoaded(true));
  }, [testsTick]);

  async function deleteTest(t: InstituteTestRow, force: boolean) {
    setBusy(t.id); setTestErr(''); setTestNotice('');
    try {
      const r = await deleteInstituteTest(t.id, force);
      setTests((prev) => prev.filter((x) => x.id !== t.id));
      setDelFor(null); setDelAttempts(0);
      setTestNotice(r.attempts_deleted ? `"${t.title}" deleted along with ${r.attempts_deleted} student result(s).` : `"${t.title}" deleted.`);
    } catch (e) {
      const res = (e as { response?: { status?: number; data?: { detail?: string } } })?.response;
      if (res?.status === 409 && !force) setDelAttempts(parseInt(res.data?.detail ?? '', 10) || t.attempt_count || 1);   // ask again, naming the results that would go
      else setTestErr(errText(e, 'Could not delete that test.'));
    } finally { setBusy(null); }
  }

  // Sidebar entries are #hash anchors on this page.
  useEffect(() => {
    if (!loc.hash) { window.scrollTo({ top: 0 }); return; }
    document.getElementById(loc.hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [loc.hash, loaded, testsLoaded]);

  const renderAtt = (c: InstituteClassRow) => (
    <>
      {attErr ? <div className="td-note-err" role="alert">{attErr}</div> : !att ? <div className="td-skel" /> : att.students.length === 0 ? (
                          <p className="td-empty">No students are in this batch.</p>
                        ) : (
                          <ul className="ic-roster" aria-label={`Attendance for ${c.subject}`}>
                            {att.students.map((s) => (
                              <li key={s.student_id}><span>{s.name}</span><span className={`td-chip ic-mark-${s.status}`}>{MARK_LABEL[s.status]}</span></li>
                            ))}
                          </ul>
                        )}
    </>
  );
  const renderMove = (c: InstituteClassRow) => (
    <>
      <form className="ic-form" onSubmit={(e) => { e.preventDefault(); saveMove(c); }}>
                          <label>New start<input type="datetime-local" value={mStart} onChange={(e) => setMStart(e.target.value)} required /></label>
                          <label>New end<input type="datetime-local" value={mEnd} onChange={(e) => setMEnd(e.target.value)} required /></label>
                          <label className="ic-grow">Reason (optional)<input value={mReason} maxLength={300} onChange={(e) => setMReason(e.target.value)} placeholder="Shown to students and parents" /></label>
                          <button type="submit" className="btn-sm" disabled={busy === c.id}>{busy === c.id ? 'Moving…' : 'Move class'}</button>
                          <button type="button" className="btn-sm btn-ghost" onClick={() => setMoveFor(null)}>Keep as is</button>
                        </form>
    </>
  );
  const renderCancel = (c: InstituteClassRow) => (
    <>
      <form className="ic-form" onSubmit={(e) => { e.preventDefault(); doCancel(c); }}>
                          <p className="ic-confirm">Cancel <b>{c.subject}</b> for {c.batch_name} on {when(c.start_time)}? {c.student_count} student{c.student_count === 1 ? '' : 's'} and their parents will be told.</p>
                          <label className="ic-grow">Reason (optional)<input value={cReason} maxLength={300} onChange={(e) => setCReason(e.target.value)} placeholder="Shown to students and parents" /></label>
                          <button type="submit" className="btn-sm ic-danger" disabled={busy === c.id}>{busy === c.id ? 'Cancelling…' : 'Yes, cancel the class'}</button>
                          <button type="button" className="btn-sm btn-ghost" onClick={() => setCancelFor(null)}>Keep it</button>
                        </form>
    </>
  );

  const attCell = (c: InstituteClassRow) => {
    if (c.status === 'cancelled') return <span className="ic-dim">—</span>;
    if (c.present_count + c.absent_count === 0) return <span className="ic-dim">{c.status === 'scheduled' ? 'Not started' : 'Not marked'}</span>;
    return (
      <span className="ic-att">
        <b className="ic-ok">{c.present_count}</b> present{c.late_count > 0 && <> ({c.late_count} late)</>}
        {' · '}<b className={c.absent_count ? 'io-warn' : ''}>{c.absent_count}</b> absent
        {c.unmarked_count > 0 && <> · {c.unmarked_count} not marked</>}
      </span>
    );
  };

  const [selId, setSelId] = useState<string | null>(null);
  const selected = rows.find((r) => r.id === selId) || null;
  const todayKey = ymd(new Date());
  const days = Array.from({ length: 7 }, (_, i) => addDays(weekStart, i));
  const byDay = (d: Date) => rows.filter((r) => ymd(parseUtc(r.start_time)) === ymd(d));
  const weekGrid = (
    <>
      <div className="ic-week" role="list" aria-label="Classes this week">
        {days.map((d) => {
          const list = byDay(d);
          return (
            <div key={ymd(d)} role="listitem" className={`ic-day${ymd(d) === todayKey ? ' today' : ''}`} aria-label={d.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })}>
              <div className="ic-dayhead"><span>{d.toLocaleDateString(undefined, { weekday: 'short' })}</span><b>{d.getDate()}</b></div>
              {list.length === 0 ? <span className="ic-dim ic-none">No classes</span> : list.map((c) => (
                <button type="button" key={c.id} className={`ic-slot ic-slot-${c.status}${selId === c.id ? ' sel' : ''}`} aria-pressed={selId === c.id}
                  onClick={() => { setSelId(selId === c.id ? null : c.id); setAttFor(null); setMoveFor(null); setCancelFor(null); }}>
                  <span className="ic-slot-time">{timeOnly(c.start_time)} – {timeOnly(c.end_time)}</span>
                  <strong>{c.subject}</strong>
                  <small>{c.batch_name}{c.teacher_name ? ` · ${c.teacher_name}` : ''}</small>
                  {c.status !== 'scheduled' && <small className="ic-slot-tag">{STATUS_LABEL[c.status]}</small>}
                </button>
              ))}
            </div>
          );
        })}
      </div>
      {rows.length >= 300 && <p className="id-note">Showing the first 300 classes of this week. Narrow it with the batch or teacher filter.</p>}
      {selected && (
        <div className="ic-detail" role="region" aria-label={`${selected.subject}, ${selected.batch_name}`}>
          <p style={{ margin: '0 0 8px' }}><strong>{selected.subject}</strong> · {selected.batch_name} · {when(selected.start_time)} – {timeOnly(selected.end_time)}
            {' · '}{selected.teacher_name || 'no teacher set'} · <span className={`td-chip ic-chip-${selected.status}`}>{STATUS_LABEL[selected.status]}</span>
            {selected.status === 'cancelled' && selected.cancel_reason && <small className="io-to"> {selected.cancel_reason}</small>}</p>
          <p style={{ margin: '0 0 8px' }}>{attCell(selected)}</p>
          <div className="ic-actions" style={{ textAlign: 'left' }}>
            <button type="button" className="btn-sm btn-ghost" aria-expanded={attFor === selected.id} onClick={() => openAttendance(selected.id)}>{attFor === selected.id ? 'Hide attendance' : 'Attendance'}</button>
            {selected.status === 'scheduled' && (
              <>
                <button type="button" className="btn-sm btn-ghost" disabled={busy === selected.id} onClick={() => openMove(selected)}>Move</button>
                <button type="button" className="btn-sm btn-ghost" disabled={busy === selected.id}
                  onClick={() => { setCancelFor(selected.id); setCReason(''); setMoveFor(null); setAttFor(null); }}>Cancel</button>
              </>
            )}
          </div>
          {attFor === selected.id && <div className="ic-sub-card">{renderAtt(selected)}</div>}
          {moveFor === selected.id && <div className="ic-sub-card">{renderMove(selected)}</div>}
          {cancelFor === selected.id && <div className="ic-sub-card">{renderCancel(selected)}</div>}
        </div>
      )}
    </>
  );

  return (
    <Layout>
      <h1>Classes &amp; tests</h1>

      <section className="td-panel io-panel" id="timetable" aria-label="Timetable">
        <div className="td-head">
          <h2>Timetable</h2>
          <div className="ic-viewbar">
            <div className="ic-seg" role="group" aria-label="Timetable view">
              <button type="button" className={view === 'week' ? 'on' : ''} aria-pressed={view === 'week'} onClick={() => setView('week')}>Week</button>
              <button type="button" className={view === 'list' ? 'on' : ''} aria-pressed={view === 'list'} onClick={() => setView('list')}>List</button>
            </div>
            <button type="button" className="btn-sm" aria-expanded={schedOpen} onClick={() => { setSchedOpen((o) => !o); setSErr(''); }}>
              {schedOpen ? 'Close' : 'Schedule a class'}
            </button>
          </div>
        </div>

        {schedOpen && (
          <form className="ic-form ic-sched" onSubmit={saveSchedule} aria-label="Schedule a class">
            <label>Batch
              <select value={sBatch} onChange={(e) => pickBatch(e.target.value)} required>
                <option value="">Choose a batch…</option>
                {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select>
            </label>
            <label>Teacher (optional)
              <select value={sTeacher} onChange={(e) => setSTeacher(e.target.value)} disabled={!sBatch}>
                <option value="">{sBatch ? (teachersForBatch.length ? 'No specific teacher' : 'No teacher assigned to this batch') : 'Pick a batch first'}</option>
                {teachersForBatch.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
            </label>
            <label className="ic-grow">Subject<input value={sSubject} maxLength={100} onChange={(e) => setSSubject(e.target.value)} placeholder="e.g. Physics" required /></label>
            <label>Starts<input type="datetime-local" value={sStart} onChange={(e) => { setSStart(e.target.value); if (!sEnd && e.target.value) { const d = new Date(e.target.value); d.setHours(d.getHours() + 1); setSEnd(`${ymd(d)}T${pad2(d.getHours())}:${pad2(d.getMinutes())}`); } }} required /></label>
            <label>Ends<input type="datetime-local" value={sEnd} onChange={(e) => setSEnd(e.target.value)} required /></label>
            <button type="submit" className="btn-sm" disabled={sBusy}>{sBusy ? 'Scheduling…' : 'Schedule class'}</button>
            <p className="id-note ic-confirm">The batch&apos;s students and parents are told right away, and the batch&apos;s teachers see it in their notifications.</p>
            {sErr && <div className="td-note-err ic-confirm" role="alert">{sErr}</div>}
          </form>
        )}

        <div className="ic-filters">
          {view === 'list' && <>
            <label>From<input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
            <label>To<input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
          </>}
          <label>Batch
            <select value={batchId} onChange={(e) => setBatchId(e.target.value)}>
              <option value="">All batches</option>
              {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>
          <label>Teacher
            <select value={teacherId} onChange={(e) => setTeacherId(e.target.value)}>
              <option value="">All teachers</option>
              {teachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </label>
          <label>Status
            <select value={status} onChange={(e) => setStatus(e.target.value as '' | ClassStatusFilter)}>
              <option value="">Any</option>
              <option value="scheduled">Upcoming</option>
              <option value="completed">Done</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </label>
        </div>
        {filtersFailed && (
          <div className="td-note-err" role="alert">
            Could not load the batch and teacher filters, so only &quot;All&quot; is available.{' '}
            <button type="button" className="td-link td-linkbtn" onClick={() => setFiltersTick((t) => t + 1)}>Try again</button>
          </div>
        )}
        {view === 'week' && (
          <div className="ic-weeknav" role="group" aria-label="Week">
            <button type="button" className="btn-sm btn-ghost" onClick={() => setWeekStart((w) => addDays(w, -7))} aria-label="Previous week">‹ Prev</button>
            <strong aria-live="polite">{weekStart.toLocaleDateString(undefined, { day: 'numeric', month: 'short' })} – {addDays(weekStart, 6).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}</strong>
            <button type="button" className="btn-sm btn-ghost" onClick={() => setWeekStart(mondayOf(new Date()))}>This week</button>
            <button type="button" className="btn-sm btn-ghost" onClick={() => setWeekStart((w) => addDays(w, 7))} aria-label="Next week">Next ›</button>
          </div>
        )}
        {view === 'list' && !from && !to && <p className="id-note ic-hint">Showing the last 7 days and the next 30. Pick dates to look further (up to 92 days at a time).</p>}

        {err && rows.length > 0 && <div className="td-note-err" role="alert">{err}</div>}
        {notice && <div className="ic-ok-note" role="status">{notice}</div>}

        {!loaded ? <div className="td-skel" /> : rows.length === 0 && err ? (
          <ErrorState message="Could not load the timetable." onRetry={load} />
        ) : view === 'week' ? weekGrid : rows.length === 0 ? (
          <p className="td-empty">No classes in this range. Use &quot;Schedule a class&quot; above, or teachers schedule from their own dashboard.</p>
        ) : (
          <div className="io-scroll">
            <table className="io-table ic-table">
              <thead><tr><th>When</th><th>Class</th><th>Teacher</th><th>Status</th><th>Attendance</th><th /></tr></thead>
              <tbody>
                {rows.map((c) => (
                  <Fragment key={c.id}>
                    <tr className={c.status === 'cancelled' ? 'ic-cancelled' : ''}>
                      <td data-label="When">{when(c.start_time)}<small> – {timeOnly(c.end_time)}</small></td>
                      <td data-label="Class"><strong>{c.subject}</strong><br /><small>{c.batch_name} · {c.student_count} student{c.student_count === 1 ? '' : 's'}</small></td>
                      <td data-label="Teacher">{c.teacher_name || <span className="ic-dim">—</span>}</td>
                      <td data-label="Status">
                        <span className={`td-chip ic-chip-${c.status}`}>{STATUS_LABEL[c.status]}</span>
                        {c.status === 'cancelled' && c.cancel_reason && <small className="io-to">{c.cancel_reason}</small>}
                      </td>
                      <td data-label="Attendance">{attCell(c)}</td>
                      <td className="ic-actions">
                        <button type="button" className="btn-sm btn-ghost" aria-expanded={attFor === c.id} onClick={() => openAttendance(c.id)}>
                          {attFor === c.id ? 'Hide' : 'Attendance'}
                        </button>
                        {c.status === 'scheduled' && (
                          <>
                            <button type="button" className="btn-sm btn-ghost" disabled={busy === c.id} onClick={() => openMove(c)}>Move</button>
                            <button type="button" className="btn-sm btn-ghost" disabled={busy === c.id}
                              onClick={() => { setCancelFor(c.id); setCReason(''); setMoveFor(null); setAttFor(null); }}>Cancel</button>
                          </>
                        )}
                      </td>
                    </tr>

                    {attFor === c.id && <tr className="ic-sub"><td colSpan={6}>{renderAtt(c)}</td></tr>}
                    {moveFor === c.id && <tr className="ic-sub"><td colSpan={6}>{renderMove(c)}</td></tr>}
                    {cancelFor === c.id && <tr className="ic-sub"><td colSpan={6}>{renderCancel(c)}</td></tr>}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="td-panel io-panel" id="tests" aria-label="Tests">
        <div className="td-head"><h2>Tests</h2></div>
        {testErr && !(testsFailed && tests.length === 0) && <div className="td-note-err" role="alert">{testErr}</div>}
        {testNotice && <div className="ic-ok-note" role="status">{testNotice}</div>}
        {!testsLoaded ? <div className="td-skel" /> : tests.length === 0 && testsFailed ? (
          <ErrorState message="Could not load tests." onRetry={() => setTestsTick((t) => t + 1)} />
        ) : tests.length === 0 ? (
          <p className="td-empty">No tests yet. Teachers create tests from their own dashboard.</p>
        ) : (
          <div className="io-scroll">
            <table className="io-table ic-table">
              <thead><tr><th>Test</th><th>Batch</th><th>Teacher</th><th>Questions</th><th>Attempts</th><th /></tr></thead>
              <tbody>
                {tests.map((t) => (
                  <Fragment key={t.id}>
                    <tr>
                      <td data-label="Test"><strong>{t.title}</strong><br /><small>{t.test_type === 'mcq_auto' ? 'Auto-graded' : 'Document'} · {t.duration_minutes} min</small></td>
                      <td data-label="Batch">{t.batch_name || <span className="ic-dim">All students</span>}</td>
                      <td data-label="Teacher">{t.teacher_name || <span className="ic-dim">—</span>}</td>
                      <td data-label="Questions">{t.test_type === 'mcq_auto' ? t.question_count : <span className="ic-dim">—</span>}</td>
                      <td data-label="Attempts">{t.attempt_count}</td>
                      <td className="ic-actions">
                        <button type="button" className="btn-sm btn-ghost" disabled={busy === t.id} onClick={() => { setDelFor(t.id); setDelAttempts(0); setTestErr(''); }}>Delete</button>
                      </td>
                    </tr>
                    {delFor === t.id && (
                      <tr className="ic-sub"><td colSpan={6}>
                        <div className="ic-form">
                          <p className="ic-confirm">
                            {delAttempts > 0
                              ? <>{delAttempts} student attempt{delAttempts === 1 ? '' : 's'} exist on <b>{t.title}</b>. Deleting it also deletes their results. This cannot be undone.</>
                              : <>Delete <b>{t.title}</b>? This cannot be undone.</>}
                          </p>
                          <button type="button" className="btn-sm ic-danger" disabled={busy === t.id}
                            onClick={() => deleteTest(t, delAttempts > 0)}>
                            {busy === t.id ? 'Deleting…' : delAttempts > 0 ? 'Delete the test and the results' : 'Yes, delete'}
                          </button>
                          <button type="button" className="btn-sm btn-ghost" onClick={() => { setDelFor(null); setDelAttempts(0); }}>Keep it</button>
                        </div>
                      </td></tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </Layout>
  );
}
