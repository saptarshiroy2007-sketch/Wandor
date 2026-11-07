import { useEffect, useState } from 'react';
import {
  listInstituteStudents, createInstituteStudent, deleteInstituteStudent, listInstituteBatches, updateInstituteStudent,
  setInstituteStudentPassword, setInstituteParentPin, listFeeRecords, BatchOut, type FeeRecordDetail,
} from '../api/client';
import Layout from '../components/Layout';
import { ListSkeleton, EmptyState, ErrorState } from '../components/ListState';
import StudentDetail, { pendingOf } from '../components/StudentDetail';
import { errText } from '../lib/errors';

interface StudentRow {
  id: string; name: string; phone: string; parent_phone?: string | null; batch_id?: string | null;
  batch_name?: string | null; has_login?: boolean; has_parent_login?: boolean;
}

const rupees = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`;

export default function InstituteStudents() {
  const [students, setStudents] = useState<StudentRow[]>([]);
  const [batches, setBatches] = useState<BatchOut[]>([]);
  const [filter, setFilter] = useState('');
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [parentPhone, setParentPhone] = useState('');
  const [batchId, setBatchId] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);       // student whose details are open
  const [editId, setEditId] = useState<string | null>(null);       // student being edited
  const [eName, setEName] = useState('');
  const [ePhone, setEPhone] = useState('');
  const [eParent, setEParent] = useState('');
  const [eBatch, setEBatch] = useState('');
  const [fees, setFees] = useState<FeeRecordDetail[] | null>(null);
  const [notice, setNotice] = useState('');
  const [studentsFailed, setStudentsFailed] = useState(false);

  function refresh() {
    listInstituteStudents(filter || undefined)
      .then((list) => { setStudents(list); setStudentsFailed(false); })
      .catch((e) => { setStudentsFailed(true); setError(errText(e, 'Could not load students')); })
      .finally(() => setLoaded(true));
  }
  useEffect(() => { listInstituteBatches().then(setBatches).catch(() => {}); }, []);
  useEffect(() => { listFeeRecords().then(setFees).catch(() => setFees(null)); }, []);
  useEffect(refresh, [filter]);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setSaving(true);
    try {
      await createInstituteStudent({ name, phone, parent_phone: parentPhone || undefined, batch_id: batchId || undefined, password });
      setName(''); setPhone(''); setParentPhone(''); setPassword('');
      refresh();
    } catch (err) {
      setError(errText(err, 'Could not add student'));
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(s: StudentRow) {
    if (!confirm(`Delete ${s.name}? This also removes their attendance and test attempts.`)) return;
    try { await deleteInstituteStudent(s.id); setError(''); refresh(); }
    catch (err) { setError(errText(err, 'Could not delete student')); }
  }

  function startEdit(s: StudentRow) {
    setEditId(s.id); setEName(s.name); setEPhone(s.phone); setEParent(s.parent_phone || ''); setEBatch(s.batch_id || '');
    setError(''); setNotice('');
  }

  async function saveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editId) return;
    setError(''); setNotice('');
    try {
      await updateInstituteStudent(editId, {
        name: eName, phone: ePhone, parent_phone: eParent.trim() || null, batch_id: eBatch || null,
      });
      setEditId(null); setNotice('Student updated.'); refresh();
    } catch (err) { setError(errText(err, 'Could not update student')); }
  }

  async function askPin(s: StudentRow, parent: boolean) {
    const label = parent ? `parent PIN for ${s.name}` : `login PIN for ${s.name}`;
    const pin = window.prompt(`New ${label} (at least 4 characters):`);
    if (pin === null) return;
    if (pin.length < 4) { setError('A PIN must be at least 4 characters.'); return; }
    setError(''); setNotice('');
    try {
      if (parent) await setInstituteParentPin(s.id, pin); else await setInstituteStudentPassword(s.id, pin);
      setNotice(parent ? `Parent login is ready for ${s.name}.` : `Login PIN changed for ${s.name}.`);
      refresh();
    } catch (err) { setError(errText(err, 'Could not save the PIN')); }
  }

  return (
    <Layout>
      <h1>Students</h1>

      <form onSubmit={handleAdd} className="card stack">
        <div className="hstack">
          <input required maxLength={200} placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} style={{ flex: 2 }} />
          <input required placeholder="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} style={{ flex: 1 }} />
        </div>
        <div className="hstack">
          <input placeholder="Parent phone (optional)" value={parentPhone} onChange={(e) => setParentPhone(e.target.value)} style={{ flex: 1 }} />
          <select value={batchId} onChange={(e) => setBatchId(e.target.value)} style={{ flex: 1 }}>
            <option value="">No batch</option>
            {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
        </div>
        <input required minLength={4} placeholder="Login PIN for student (min 4)" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p className="error">{error}</p>}
        <button type="submit" disabled={saving}>{saving ? 'Adding…' : 'Add student'}</button>
      </form>
      {notice && <p className="ok" role="status">{notice}</p>}

      <div className="hstack" style={{ margin: '12px 0' }}>
        <h2 style={{ margin: 0, flex: 1 }}>All students ({students.length})</h2>
        <select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">All batches</option>
          {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select>
      </div>
      {!loaded ? (
        <ListSkeleton />
      ) : students.length === 0 && studentsFailed ? (
        <ErrorState message="Could not load students." onRetry={refresh} />
      ) : students.length === 0 ? (
        <EmptyState title={filter ? 'No students in this batch' : 'No students yet'} hint={filter ? 'Pick another batch, or add a student above.' : 'Add your first student with the form above.'} />
      ) : (
        students.map((s) => {
          const pending = (fees || []).filter((f) => f.student_id === s.id).reduce((t, f) => t + pendingOf(f), 0);
          return (
            <div className="card" key={s.id}>
              <div className="row">
                <div>
                  <div>{s.name} <span style={{ color: 'var(--muted)', fontSize: 13 }}>{s.phone}</span></div>
                  <p style={{ margin: '2px 0 0', fontSize: 13 }}>
                    {s.batch_name || 'No batch'}
                    {' · '}{s.has_parent_login ? 'Parent login on' : 'No parent login yet'}
                    {pending > 0 && <span className="badge" style={{ marginLeft: 8 }}>{rupees(pending)} pending</span>}
                  </p>
                </div>
                <div className="hstack" style={{ flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                  <button className="btn-ghost btn-sm" onClick={() => setOpenId(openId === s.id ? null : s.id)}>
                    {openId === s.id ? 'Hide details' : 'View details'}
                  </button>
                  <button className="btn-ghost btn-sm" onClick={() => startEdit(s)}>Edit</button>
                  <button className="btn-ghost btn-sm" onClick={() => askPin(s, true)}>{s.has_parent_login ? 'Reset parent PIN' : 'Set parent PIN'}</button>
                  <button className="btn-ghost btn-sm" onClick={() => askPin(s, false)}>Reset PIN</button>
                  <button className="btn-ghost btn-sm" onClick={() => handleDelete(s)}>Delete</button>
                </div>
              </div>
              {editId === s.id && (
                <form onSubmit={saveEdit} className="stack" style={{ marginTop: 10 }}>
                  <div className="hstack">
                    <input required maxLength={120} aria-label="Name" value={eName} onChange={(e) => setEName(e.target.value)} style={{ flex: 2 }} />
                    <input required aria-label="Phone" value={ePhone} onChange={(e) => setEPhone(e.target.value)} style={{ flex: 1 }} />
                  </div>
                  <div className="hstack">
                    <input aria-label="Parent phone" placeholder="Parent phone (optional)" value={eParent} onChange={(e) => setEParent(e.target.value)} style={{ flex: 1 }} />
                    <select aria-label="Batch" value={eBatch} onChange={(e) => setEBatch(e.target.value)} style={{ flex: 1 }}>
                      <option value="">No batch</option>
                      {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                    </select>
                  </div>
                  <div className="hstack">
                    <button type="submit" className="btn-sm">Save</button>
                    <button type="button" className="btn-ghost btn-sm" onClick={() => setEditId(null)}>Cancel</button>
                  </div>
                </form>
              )}
              {openId === s.id && <StudentDetail student={s} fees={fees} />}
            </div>
          );
        })
      )}
    </Layout>
  );
}
