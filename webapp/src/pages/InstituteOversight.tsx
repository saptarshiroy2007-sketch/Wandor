import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import {
  TeacherActivity, AdminParentRequest, Announcement, BatchOut, getTeacherActivity, listInstituteParentRequests, updateInstituteParentRequest,
  listInstituteAnnouncements, postInstituteAnnouncement, getInstitutePhoneAlerts, Priority, deleteInstituteAnnouncement, listInstituteBatches,
} from '../api/client';
import Layout from '../components/Layout';
import { parseUtc } from '../lib/money';
import PriorityPicker, { ImportantBadge } from '../components/PriorityPicker';
import '../components/institute-dash.css';
import { errText } from '../lib/errors';
import { ErrorState } from '../components/ListState';

const when = (iso: string) => parseUtc(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
const WINDOWS = [7, 30, 90];
const PAGE = 10;

/** Institute admin: what each teacher did (read-only) and every parent message in the institute. */
export default function InstituteOversight() {
  const loc = useLocation();
  const [days, setDays] = useState(30);
  const [rows, setRows] = useState<TeacherActivity[]>([]);
  const [actLoaded, setActLoaded] = useState(false);
  const [actErr, setActErr] = useState('');
  const [actTick, setActTick] = useState(0); // retry button

  const [reqs, setReqs] = useState<AdminParentRequest[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [reqLoaded, setReqLoaded] = useState(false);
  const [reqErr, setReqErr] = useState('');
  const [showDone, setShowDone] = useState(false);
  const [replyFor, setReplyFor] = useState<string | null>(null);
  const [replyText, setReplyText] = useState('');
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setActErr('');
    getTeacherActivity(days).then((d) => alive && setRows(d.teachers))
      .catch((e) => alive && setActErr(errText(e, 'Could not load teacher activity.')))
      .finally(() => alive && setActLoaded(true));
    return () => { alive = false; };
  }, [days, actTick]);

  // Sidebar entries are #hash anchors on this page.
  useEffect(() => {
    if (!loc.hash) { window.scrollTo({ top: 0 }); return; }
    document.getElementById(loc.hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [loc.hash, actLoaded, reqLoaded]);

  function loadReqs() {
    listInstituteParentRequests(showDone ? undefined : 'open', PAGE, page * PAGE)
      .then((d) => {
        if (d.items.length === 0 && d.total > 0 && page > 0) { setPage(Math.max(0, Math.ceil(d.total / PAGE) - 1)); return; }
        setReqs(d.items); setTotal(d.total);
      }).then(() => setReqErr(''))
      .catch((e) => setReqErr(errText(e, 'Could not load parent messages.')))
      .finally(() => setReqLoaded(true));
  }
  useEffect(() => { loadReqs(); const t = setInterval(loadReqs, 30000); return () => clearInterval(t); }, [page, showDone]);

  async function act(id: string, p: { status?: 'seen' | 'resolved'; reply?: string }) {
    setBusy(id); setReqErr('');
    try {
      await updateInstituteParentRequest(id, p);
      if (p.reply) { setReplyFor(null); setReplyText(''); }
      loadReqs();
    } catch (e) { setReqErr(errText(e, 'Could not update that request.')); }
    finally { setBusy(null); }
  }

  const shown = reqs;
  const unstaffed = reqs.filter((r) => r.unassigned && r.status !== 'resolved').length;
  const pages = Math.max(1, Math.ceil(total / PAGE));

  // announcements the admin posts (teachers are notified, parents see them)
  const [anns, setAnns] = useState<Announcement[]>([]);
  const [annLoaded, setAnnLoaded] = useState(false);
  const [annFailed, setAnnFailed] = useState(false);
  const [batches, setBatches] = useState<BatchOut[]>([]);
  const [batchesFailed, setBatchesFailed] = useState(false);
  const [annTick, setAnnTick] = useState(0); // retry buttons
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [batchId, setBatchId] = useState('');
  const [priority, setPriority] = useState<Priority>('normal');
  const [phoneAlerts, setPhoneAlerts] = useState<boolean | null>(null);
  const [posting, setPosting] = useState(false);
  const [annErr, setAnnErr] = useState('');
  useEffect(() => {
    listInstituteAnnouncements().then((a) => { setAnns(a); setAnnFailed(false); }).catch(() => setAnnFailed(true)).finally(() => setAnnLoaded(true));
    listInstituteBatches().then((b) => { setBatches(b); setBatchesFailed(false); }).catch(() => setBatchesFailed(true));
    getInstitutePhoneAlerts().then(setPhoneAlerts).catch(() => {});
  }, [annTick]);
  async function post(e: React.FormEvent) {
    e.preventDefault();
    if (posting) return;
    setPosting(true); setAnnErr('');
    try {
      const a = await postInstituteAnnouncement({ title: title.trim(), body: text.trim(), batch_id: batchId || null, priority });
      setAnns((prev) => [a, ...prev]); setTitle(''); setText(''); setBatchId(''); setPriority('normal');
    } catch (e2) { setAnnErr(errText(e2, 'Could not post the announcement.')); }
    finally { setPosting(false); }
  }
  async function removeAnn(id: string) {
    if (!window.confirm('Delete this announcement? Parents and students will no longer see it.')) return;
    try { await deleteInstituteAnnouncement(id); setAnns((prev) => prev.filter((a) => a.id !== id)); }
    catch (e3) { setAnnErr(errText(e3, 'Could not delete it.')); }
  }

  return (
    <Layout>
      <h1>Teacher activity &amp; parent inbox</h1>

      <section className="td-panel io-panel" id="activity" aria-label="Teacher activity">
        <div className="td-head">
          <h2>Teacher activity</h2>
          <div className="io-windows" role="group" aria-label="Time window">
            {WINDOWS.map((d) => (
              <button key={d} type="button" className={`btn-sm ${d === days ? '' : 'btn-ghost'}`} aria-pressed={d === days} onClick={() => setDays(d)}>{d} days</button>
            ))}
          </div>
        </div>
        {actErr && rows.length > 0 && <div className="td-note-err" role="alert">{actErr}</div>}
        {!actLoaded ? <div className="td-skel" /> : rows.length === 0 && actErr ? (
          <ErrorState message="Could not load teacher activity." onRetry={() => setActTick((t) => t + 1)} />
        ) : rows.length === 0 ? (
          <p className="td-empty">No teachers yet. Add teachers from the Overview page.</p>
        ) : (
          <div className="io-scroll">
            <table className="io-table">
              <thead><tr>
                <th>Teacher</th><th>Batches</th><th title="Classes that ended in this window and were not cancelled">Classes taught</th>
                <th title="Taught but no attendance recorded">Unmarked</th><th>Cancelled</th><th>Attendance marks</th>
                <th title="All time">Tests created</th><th>Parent replies</th>
              </tr></thead>
              <tbody>
                {rows.map((t) => (
                  <tr key={t.id}>
                    <td><strong>{t.name}</strong><br /><small>{t.phone}</small></td>
                    <td>{t.batches.length ? t.batches.map((b) => b.name).join(', ') : <span className="io-warn">None assigned</span>}</td>
                    <td>{t.classes_taught}</td>
                    <td>{t.classes_unmarked > 0 ? <span className="io-warn">{t.classes_unmarked}</span> : 0}</td>
                    <td>{t.classes_cancelled}</td>
                    <td>{t.attendance_marks}<small> in {t.attendance_sessions_marked} classes</small></td>
                    <td>{t.tests_created}</td>
                    <td>{t.parent_replies}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="id-note">Classes, attendance and replies follow the window; tests created is all time.</p>
      </section>

      <section className="td-panel io-panel" id="inbox" aria-label="Parent inbox">
        <div className="td-head">
          <h2>Parent messages{!showDone && total > 0 && <span className="td-count">{total}</span>}</h2>
          <button type="button" className="td-link td-linkbtn" onClick={() => { setShowDone((v) => !v); setPage(0); setReqLoaded(false); }}>{showDone ? 'Show open only' : 'Show resolved too'}</button>
        </div>
        {unstaffed > 0 && <div className="io-banner" role="status">{unstaffed} open {unstaffed === 1 ? 'message on this page is' : 'messages on this page are'} for a batch with no teacher assigned. Only you can answer {unstaffed === 1 ? 'it' : 'them'}.</div>}
        {reqErr && shown.length > 0 && <div className="td-note-err" role="alert">{reqErr}</div>}
        {!reqLoaded ? <><div className="td-skel" /><div className="td-skel" /></> : shown.length === 0 && reqErr ? (
          <ErrorState message="Could not load parent messages." onRetry={loadReqs} />
        ) : shown.length === 0 ? (
          <p className="td-empty">{showDone ? 'Messages and meeting requests from parents will appear here.' : 'Nothing waiting. All parent requests are resolved.'}</p>
        ) : shown.map((r) => (
          <div className={`td-req ${r.status}`} key={r.id}>
            <div className="td-req-top">
              <span className={`td-chip ${r.kind}`}>{r.kind === 'ptm' ? 'PTM request' : 'Message'}</span>
              <strong>{r.student_name}</strong>
              {r.batch_name && <small>{r.batch_name}</small>}
              <small className="td-req-when">{when(r.created_at)}</small>
              {r.status === 'new' && <span className="td-new">New</span>}
              {r.status === 'resolved' && <span className="td-status done">Resolved</span>}
            </div>
            <small className="io-to">{r.unassigned ? <span className="io-warn">No teacher assigned to this batch</span> : <>Teacher: {r.batch_teachers.join(', ')}</>}</small>
            {r.subject && r.kind === 'message' && <div className="td-req-subj">{r.subject}</div>}
            {r.kind === 'ptm' && r.preferred_time && <div className="td-req-subj">Parent prefers: {r.preferred_time}</div>}
            <p className="td-req-body">{r.body}</p>
            {r.reply && <div className="td-req-reply"><b>{r.replied_by ? `Reply by ${r.replied_by}` : 'Reply'}</b>{r.reply}</div>}
            {r.status !== 'resolved' && (replyFor === r.id ? (
              <div className="td-req-form">
                <textarea rows={3} value={replyText} maxLength={1500} autoFocus onChange={(e) => setReplyText(e.target.value)} placeholder="Write your reply to the parent" />
                <div className="td-req-actions">
                  <button type="button" className="btn btn-sm" disabled={busy === r.id || !replyText.trim()} onClick={() => act(r.id, { reply: replyText })}>{busy === r.id ? 'Sending…' : 'Send reply'}</button>
                  <button type="button" className="btn-ghost btn-sm" onClick={() => { setReplyFor(null); setReplyText(''); }}>Cancel</button>
                </div>
              </div>
            ) : (
              <div className="td-req-actions">
                <button type="button" className="btn btn-sm" onClick={() => { setReplyFor(r.id); setReplyText(''); }}>Reply</button>
                {r.status === 'new' && <button type="button" className="btn-ghost btn-sm" disabled={busy === r.id} onClick={() => act(r.id, { status: 'seen' })}>Mark seen</button>}
                <button type="button" className="btn-ghost btn-sm" disabled={busy === r.id} onClick={() => act(r.id, { status: 'resolved' })}>Resolve</button>
              </div>
            ))}
          </div>
        ))}
        {total > PAGE && (
          <div className="io-pager" role="navigation" aria-label="Parent messages pages">
            <button type="button" className="btn-ghost btn-sm" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>Previous</button>
            <span>Page {page + 1} of {pages} · {total} messages</span>
            <button type="button" className="btn-ghost btn-sm" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>Next</button>
          </div>
        )}
      </section>

      <section className="td-panel io-panel" id="announce" aria-label="Announcements">
        <div className="td-head"><h2>Announcements</h2></div>
        <p className="id-note" style={{ margin: '0 0 10px' }}>Parents and students see these on their dashboards. The teachers concerned get a notification.</p>
        <form className="td-ann-form" onSubmit={post}>
          <label htmlFor="ia-title">Title</label>
          <input id="ia-title" value={title} maxLength={120} required onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Centre closed on Monday" />
          <label htmlFor="ia-body">Message</label>
          <textarea id="ia-body" rows={3} value={text} maxLength={2000} required onChange={(e) => setText(e.target.value)} />
          <label htmlFor="ia-batch">Send to</label>
          <select id="ia-batch" value={batchId} onChange={(e) => setBatchId(e.target.value)}>
            <option value="">Whole institute</option>
            {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
          {batchesFailed && batches.length === 0 && (
            <div className="td-note-err" role="alert">
              Could not load your batches, so only &quot;Whole institute&quot; is available.{' '}
              <button type="button" className="td-link td-linkbtn" onClick={() => setAnnTick((t) => t + 1)}>Try again</button>
            </div>
          )}
          <PriorityPicker id="ia-priority" value={priority} onChange={setPriority} phoneAlerts={phoneAlerts} />
          <button className="btn btn-sm" type="submit" disabled={posting || !title.trim() || !text.trim()}>{posting ? 'Posting…' : 'Post announcement'}</button>
          {annErr && <div className="td-note-err" role="alert">{annErr}</div>}
        </form>
        <div className="td-ann-list">
          {!annLoaded ? <div className="td-skel" /> : anns.length === 0 && annFailed ? (
            <ErrorState message="Could not load your announcements." onRetry={() => setAnnTick((t) => t + 1)} />
          ) : anns.length === 0 ? (
            <p className="td-empty">Announcements you post show here.</p>
          ) : anns.slice(0, 8).map((a) => (
            <div className="td-ann" key={a.id}>
              <div><strong><ImportantBadge priority={a.priority} />{a.title}</strong><small>{a.batch_name || 'Whole institute'} · {when(a.created_at)}</small></div>
              <button type="button" className="btn-ghost btn-sm" onClick={() => removeAnn(a.id)}>Delete</button>
            </div>
          ))}
        </div>
      </section>
    </Layout>
  );
}
