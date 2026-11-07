import { useEffect, useState } from 'react';
import {
  DirectMessage, getPhoneAlerts, listSentParentMessages, listSentStudentMessages, listStudentInquiries, listStudents,
  sendParentMessage, sendStudentMessage,
} from '../api/client';
import { parseUtc } from '../lib/money';
import { errText } from '../lib/errors';
import { ErrorState } from './ListState';

const when = (iso: string) => parseUtc(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
interface Stu { id: string; name: string; batch_name?: string | null; has_parent_login?: boolean }

/** Teacher dashboard: write to ONE parent or ONE student (also how a student's inquiry is answered), and read the "please contact me" messages students send.
 *  The students list is already scoped by the server (assigned batches for an institute teacher). */
export default function TeacherMessages() {
  const [students, setStudents] = useState<Stu[]>([]);
  const [sent, setSent] = useState<DirectMessage[]>([]);
  const [sentStu, setSentStu] = useState<DirectMessage[]>([]);
  const [to, setTo] = useState<'parent' | 'student'>('parent');
  const [inq, setInq] = useState<DirectMessage[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState<{ sent?: boolean; inq?: boolean; students?: boolean }>({});
  const [tick, setTick] = useState(0); // retry buttons bump this to run the loads again
  const fail = (k: 'sent' | 'inq' | 'students', v: boolean) => setFailed((f) => (!!f[k] === v ? f : { ...f, [k]: v }));
  const [phone, setPhone] = useState<boolean | null>(null);
  const [sid, setSid] = useState('');
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () => {
      listSentParentMessages().then((m) => { if (alive) { setSent(m); fail('sent', false); } }).catch(() => alive && fail('sent', true));
      listSentStudentMessages().then((m) => { if (alive) setSentStu(m); }).catch(() => {});
      listStudentInquiries().then((m) => { if (alive) { setInq(m); fail('inq', false); } }).catch(() => alive && fail('inq', true)).finally(() => alive && setLoaded(true));
    };
    load();
    listStudents().then((s: Stu[]) => { if (alive) { setStudents(s); fail('students', false); } }).catch(() => alive && fail('students', true));
    getPhoneAlerts().then((v) => alive && setPhone(v)).catch(() => {});
    const t = setInterval(load, 30000);
    return () => { alive = false; clearInterval(t); };
  }, [tick]);

  const chosen = students.find((s) => s.id === sid);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !sid || !text.trim()) return;
    setBusy(true); setMsg(null);
    try {
      if (to === 'student') {
        const m = await sendStudentMessage(sid, text.trim());
        setSentStu((prev) => [{ ...m, student_name: chosen?.name ?? m.student_name }, ...prev]);
      } else {
        const m = await sendParentMessage(sid, text.trim());
        setSent((prev) => [{ ...m, student_name: chosen?.name ?? m.student_name }, ...prev]);
      }
      setText('');
      setMsg({ ok: true, text: 'Message sent.' });
    } catch (e2) { setMsg({ ok: false, text: errText(e2, 'Could not send the message.') }); }
    finally { setBusy(false); }
  }

  function replyTo(studentId: string) {
    setTo('student'); setSid(studentId); setMsg(null);
    setTimeout(() => { document.getElementById('pm-body')?.focus(); }, 0);
  }
  const shown = to === 'student' ? sentStu : sent;

  const hint = to === 'student'
    ? (chosen ? 'The student sees this in their Wandor app. It is never sent to their phone.' : '')
    : !chosen ? '' : chosen.has_parent_login
    ? "The parent sees this in their Wandor app."
    : phone
      ? 'This parent has no app login, so the message goes to their phone by WhatsApp / SMS.'
      : 'This parent has no app login and phone messages are not switched on for your account, so they will NOT receive it. It is saved here only.';

  return (
    <section className="td-lower td-inbox" id="messages" aria-label="Messages">
      <article className="td-panel td-inbox-main">
        <div className="td-head"><h2>Message a {to === 'student' ? 'student' : 'parent'}</h2></div>
        <form className="td-ann-form" onSubmit={send}>
          <label htmlFor="pm-to">Send to</label>
          <select id="pm-to" value={to} onChange={(e) => { setTo(e.target.value as 'parent' | 'student'); setMsg(null); }}>
            <option value="parent">A student's parent</option>
            <option value="student">The student</option>
          </select>
          <label htmlFor="pm-student">Student</label>
          <select id="pm-student" value={sid} onChange={(e) => { setSid(e.target.value); setMsg(null); }}>
            <option value="">Choose a student…</option>
            {students.map((s) => <option key={s.id} value={s.id}>{s.name}{s.batch_name ? ` (${s.batch_name})` : ''}</option>)}
          </select>
          {failed.students && students.length === 0 && (
            <div className="td-note-err" role="alert">
              Could not load your students.{' '}
              <button type="button" className="td-link td-linkbtn" onClick={() => setTick((t) => t + 1)}>Try again</button>
            </div>
          )}
          <label htmlFor="pm-body">Message to the {to === 'student' ? 'student' : 'parent'}</label>
          <textarea id="pm-body" rows={3} value={text} maxLength={1500} required onChange={(e) => setText(e.target.value)} placeholder={to === 'student' ? 'e.g. Please bring your notebook tomorrow' : 'e.g. Aarav missed class today'} />
          {hint && <small role="note" style={{ display: 'block', color: 'var(--muted)' }}>{hint}</small>}
          <button className="btn btn-sm" type="submit" disabled={busy || !sid || !text.trim()}>{busy ? 'Sending…' : 'Send message'}</button>
          {msg && <div className={msg.ok ? 'td-note-ok' : 'td-note-err'} role={msg.ok ? 'status' : 'alert'}>{msg.text}</div>}
        </form>
        <div className="td-ann-list">
          {!loaded ? <div className="td-skel" /> : shown.length === 0 && failed.sent && to === 'parent' ? (
            <ErrorState message="Could not load your sent messages." onRetry={() => setTick((t) => t + 1)} />
          ) : shown.length === 0 ? (
            <p className="td-empty">Messages you send to {to === 'student' ? 'students' : 'parents'} show here.</p>
          ) : shown.slice(0, 5).map((m) => (
            <div className="td-ann" key={m.id}>
              <div><strong>{m.student_name || 'Student'}</strong><small>{m.from_name ? `${m.from_name} · ` : ''}{when(m.created_at)}</small><p style={{ margin: '4px 0 0' }}>{m.body}</p></div>
            </div>
          ))}
        </div>
      </article>

      <article className="td-panel td-inbox-ann">
        <div className="td-head"><h2>Student messages{inq.length > 0 && <span className="td-count">{inq.length}</span>}</h2></div>
        <p className="id-note" style={{ margin: '0 0 10px' }}>Students ask you to contact them. Answer with a message to the student, or write to their parent.</p>
        <div className="td-ann-list">
          {!loaded ? <div className="td-skel" /> : inq.length === 0 && failed.inq ? (
            <ErrorState message="Could not load student messages." onRetry={() => setTick((t) => t + 1)} />
          ) : inq.length === 0 ? (
            <p className="td-empty">When a student asks you to contact them, it shows here.</p>
          ) : inq.slice(0, 8).map((m) => (
            <div className="td-ann" key={m.id}>
              <div><strong>{m.student_name || 'Student'}</strong><small>{m.batch_name ? `${m.batch_name} · ` : ''}{when(m.created_at)}</small><p style={{ margin: '4px 0 0' }}>{m.body}</p>
                <button type="button" className="td-link td-linkbtn" onClick={() => replyTo(m.student_id)}>Reply to {m.student_name || 'student'}</button></div>
            </div>
          ))}
        </div>
      </article>
    </section>
  );
}
