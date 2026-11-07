import { useEffect, useState } from 'react';
import {
  TeacherParentRequest, Announcement, Priority, getPhoneAlerts, listParentRequests, updateParentRequest,
  listAnnouncements, createAnnouncement, deleteAnnouncement, listBatches,
} from '../api/client';
import { parseUtc } from '../lib/money';
import PriorityPicker, { ImportantBadge } from './PriorityPicker';
import { errText } from '../lib/errors';
import { ErrorState } from './ListState';

const when = (iso: string) => parseUtc(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });

/** Teacher dashboard: what parents sent (messages, PTM requests) + a form to post announcements.
 *  `requests` is owned by the Dashboard so its 30 s refresh and the "new" strip share one fetch. */
export default function ParentInbox({ requests, loaded, reload, loadFailed = false }: {
  requests: TeacherParentRequest[]; loaded: boolean; reload: () => void; loadFailed?: boolean;
}) {
  const [showDone, setShowDone] = useState(false);
  const [replyFor, setReplyFor] = useState<string | null>(null);
  const [replyText, setReplyText] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState('');

  const [anns, setAnns] = useState<Announcement[]>([]);
  const [annLoaded, setAnnLoaded] = useState(false);
  const [annFailed, setAnnFailed] = useState(false);
  const [batches, setBatches] = useState<{ id: string; name: string }[]>([]);
  const [batchesFailed, setBatchesFailed] = useState(false);
  const [tick, setTick] = useState(0); // bump to run the loads again (retry buttons)
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [batchId, setBatchId] = useState('');
  const [priority, setPriority] = useState<Priority>('normal');
  const [phoneAlerts, setPhoneAlerts] = useState<boolean | null>(null);
  const [posting, setPosting] = useState(false);
  const [annErr, setAnnErr] = useState('');

  useEffect(() => {
    let alive = true;
    const load = () => listAnnouncements()
      .then((a) => { if (alive) { setAnns(a); setAnnFailed(false); } })
      .catch(() => alive && setAnnFailed(true))
      .finally(() => alive && setAnnLoaded(true));
    load();
    listBatches().then((b) => { if (alive) { setBatches(b); setBatchesFailed(false); } }).catch(() => alive && setBatchesFailed(true));
    getPhoneAlerts().then((v) => alive && setPhoneAlerts(v)).catch(() => {});
    const t = setInterval(load, 30000);
    return () => { alive = false; clearInterval(t); };
  }, [tick]);

  const open = requests.filter((r) => r.status !== 'resolved');
  const done = requests.filter((r) => r.status === 'resolved');
  const shown = showDone ? requests : open;

  async function act(id: string, p: { status?: 'seen' | 'resolved'; reply?: string }) {
    setBusy(id); setErr('');
    try {
      await updateParentRequest(id, p);
      if (p.reply) { setReplyFor(null); setReplyText(''); }
      reload();
    } catch (e) { setErr(errText(e, 'Could not update that request.')); }
    finally { setBusy(null); }
  }

  async function post(e: React.FormEvent) {
    e.preventDefault();
    if (posting) return;
    setPosting(true); setAnnErr('');
    try {
      const a = await createAnnouncement({ title: title.trim(), body: text.trim(), batch_id: batchId || null, priority });
      setAnns((prev) => [a, ...prev]);
      setTitle(''); setText(''); setBatchId(''); setPriority('normal');
    } catch (e2) { setAnnErr(errText(e2, 'Could not post the announcement.')); }
    finally { setPosting(false); }
  }

  async function remove(id: string) {
    if (!window.confirm('Delete this announcement? Parents and students will no longer see it.')) return;
    try { await deleteAnnouncement(id); setAnns((prev) => prev.filter((a) => a.id !== id)); }
    catch (e) { setAnnErr(errText(e, 'Could not delete it.')); }
  }

  return (
    <section className="td-lower td-inbox" id="parent-inbox" aria-label="Parents">
      <article className="td-panel td-inbox-main">
        <div className="td-head">
          <h2>Parent messages{open.length > 0 && <span className="td-count">{requests.filter((r) => r.status === 'new').length || open.length}</span>}</h2>
          {done.length > 0 && <button type="button" className="td-link td-linkbtn" onClick={() => setShowDone((v) => !v)}>{showDone ? 'Hide resolved' : `Show resolved (${done.length})`}</button>}
        </div>
        {err && <div className="td-note-err" role="alert">{err}</div>}
        {!loaded ? <><div className="td-skel" /><div className="td-skel" /></> : shown.length === 0 && loadFailed && requests.length === 0 ? (
          <ErrorState message="Could not load parent messages." onRetry={reload} />
        ) : shown.length === 0 ? (
          <p className="td-empty">{requests.length === 0 ? 'Messages and meeting requests from parents will appear here.' : 'Nothing waiting. All parent requests are resolved.'}</p>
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
            {r.subject && r.kind === 'message' && <div className="td-req-subj">{r.subject}</div>}
            {r.kind === 'ptm' && r.preferred_time && <div className="td-req-subj">Parent prefers: {r.preferred_time}</div>}
            <p className="td-req-body">{r.body}</p>
            {r.reply && <div className="td-req-reply"><b>Your reply</b>{r.reply}</div>}
            {r.status !== 'resolved' && (replyFor === r.id ? (
              <div className="td-req-form">
                <textarea rows={3} value={replyText} maxLength={1500} autoFocus onChange={(e) => setReplyText(e.target.value)} placeholder={r.kind === 'ptm' ? 'e.g. Saturday 5:30 pm works. See you then.' : 'Write your reply to the parent'} />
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
      </article>

      <article className="td-panel td-inbox-ann">
        <div className="td-head"><h2>Announcements</h2></div>
        <form className="td-ann-form" onSubmit={post}>
          <label htmlFor="ann-title">Title</label>
          <input id="ann-title" value={title} maxLength={120} required onChange={(e) => setTitle(e.target.value)} placeholder="e.g. No class this Friday" />
          <label htmlFor="ann-body">Message to parents</label>
          <textarea id="ann-body" rows={3} value={text} maxLength={2000} required onChange={(e) => setText(e.target.value)} />
          <label htmlFor="ann-batch">Send to</label>
          <select id="ann-batch" value={batchId} onChange={(e) => setBatchId(e.target.value)}>
            <option value="">All batches</option>
            {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
          {batchesFailed && (
            <div className="td-note-err" role="alert">
              Could not load your batches, so only &quot;All batches&quot; is available.{' '}
              <button type="button" className="td-link td-linkbtn" onClick={() => setTick((t) => t + 1)}>Try again</button>
            </div>
          )}
          <PriorityPicker id="ann-priority" value={priority} onChange={setPriority} phoneAlerts={phoneAlerts} />
          <button className="btn btn-sm" type="submit" disabled={posting || !title.trim() || !text.trim()}>{posting ? 'Posting…' : 'Post announcement'}</button>
          {annErr && <div className="td-note-err" role="alert">{annErr}</div>}
        </form>
        <div className="td-ann-list">
          {!annLoaded ? <div className="td-skel" /> : annFailed && anns.length === 0 ? (
            <ErrorState message="Could not load your announcements." onRetry={() => setTick((t) => t + 1)} />
          ) : anns.length === 0 ? (
            <p className="td-empty">Posted announcements show here, and on each parent&apos;s and student&apos;s dashboard.</p>
          ) : anns.slice(0, 5).map((a) => (
            <div className="td-ann" key={a.id}>
              <div><strong><ImportantBadge priority={a.priority} />{a.title}</strong><small>{a.from_admin ? 'From your institute admin · ' : ''}{a.batch_name || 'All batches'} · {when(a.created_at)}</small></div>
              {!a.from_admin && <button type="button" className="btn-ghost btn-sm" onClick={() => remove(a.id)}>Delete</button>}
            </div>
          ))}
        </div>
      </article>
    </section>
  );
}

