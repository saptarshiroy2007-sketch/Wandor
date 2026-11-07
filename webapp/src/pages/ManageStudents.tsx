import { useEffect, useState } from 'react';
import { createStudent, updateStudent, renameBatch, deleteBatch, listStudents, setParentPin, deleteStudent, setStudentPassword, studentAttendanceSummary, bulkImportStudents, batchAttendanceAnalytics, listBatches, createBatch, listFeeRecords, BatchOut, type FeeRecordDetail } from '../api/client';
import Layout from '../components/Layout';
import BatchManager from '../components/BatchManager';
import { ListSkeleton, EmptyState, ErrorState } from '../components/ListState';
import StudentDetail, { pendingOf } from '../components/StudentDetail';
import { useTeacherMode } from '../lib/teacherMode';
import { errText } from '../lib/errors';

interface StudentOut {
  id: string; name: string; phone: string; parent_phone?: string | null;
  batch_id?: string | null; batch_name?: string | null; has_login: boolean; has_parent_login: boolean;
}

export default function ManageStudents() {
  const { institute } = useTeacherMode(); // institute teacher: assigned batches only, no fees, no roster/batch management
  const [students, setStudents] = useState<StudentOut[]>([]);
  // null = this student has no classes marked yet: show a dash, not a misleading 0%.
  const [attendance, setAttendance] = useState<Record<string, number | null>>({});
  const [rosterFailed, setRosterFailed] = useState(false);
  const [batches, setBatches] = useState<BatchOut[]>([]);
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [parentPhone, setParentPhone] = useState('');
  const [batchId, setBatchId] = useState('');
  const [showNewBatch, setShowNewBatch] = useState(false);
  const [newBatchName, setNewBatchName] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const [importFile, setImportFile] = useState<File | null>(null);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState<{
    created_count: number; skipped_count: number; skipped: { row: number; phone: string; reason: string }[];
  } | null>(null);
  const [importError, setImportError] = useState('');

  const [analyticsBatchId, setAnalyticsBatchId] = useState('');
  const [analytics, setAnalytics] = useState<{
    batch_id: string; batch_name: string; student_count: number; batch_average_pct: number;
    students: { student_id: string; student_name: string; attendance_pct: number; present_count: number; total_classes: number }[];
  } | null>(null);
  const [analyticsError, setAnalyticsError] = useState('');
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [rosterLoaded, setRosterLoaded] = useState(false);
  const [fees, setFees] = useState<FeeRecordDetail[] | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [editId, setEditId] = useState<string | null>(null);
  const [eName, setEName] = useState('');
  const [ePhone, setEPhone] = useState('');
  const [eParent, setEParent] = useState('');
  const [eBatch, setEBatch] = useState('');
  const [editError, setEditError] = useState('');
  const [editSaving, setEditSaving] = useState(false);
  const [notice, setNotice] = useState('');
  const [showBatches, setShowBatches] = useState(false);

  function refresh() {
    if (!institute) listFeeRecords().then(setFees).catch(() => setFees(null));
    listStudents().then((list) => {
      setRosterLoaded(true);
      setRosterFailed(false);
      setStudents(list);
      // Fired per-student rather than a bulk endpoint - fine for typical coaching-centre
      // roster sizes, but revisit with a bulk /attendance/summary endpoint if this ever
      // needs to scale to hundreds of students on one screen.
      list.forEach((s: StudentOut) => {
        studentAttendanceSummary(s.id)
          .then((summary) => setAttendance((prev) => ({ ...prev, [s.id]: summary.total_classes > 0 ? summary.attendance_pct : null })))
          .catch(() => {});
      });
    }).catch(() => { setRosterFailed(true); setRosterLoaded(true); });
  }

  function refreshBatches() {
    listBatches().then(setBatches);
  }

  useEffect(() => { refresh(); refreshBatches(); }, [institute]);

  async function handleCreateBatch() {
    if (!newBatchName.trim()) return;
    try {
      const b = await createBatch(newBatchName.trim());
      setBatches((prev) => [...prev, b].sort((a, c) => a.name.localeCompare(c.name)));
      setBatchId(b.id);
      setNewBatchName('');
      setShowNewBatch(false);
    } catch (err) {
      setError(errText(err, 'Could not create batch'));
    }
  }

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setSaving(true);
    try {
      await createStudent({ name, phone, parent_phone: parentPhone || undefined, batch_id: batchId || undefined, password });
      setName(''); setPhone(''); setParentPhone(''); setBatchId(''); setPassword('');
      refresh();
    } catch (err) {
      setError(errText(err, 'Could not add student'));
    } finally {
      setSaving(false);
    }
  }

  async function handleImport(e: React.FormEvent) {
    e.preventDefault();
    if (!importFile) return;
    setImportError('');
    setImporting(true);
    try {
      const result = await bulkImportStudents(importFile);
      setImportResult(result);
      setImportFile(null);
      refresh();
      refreshBatches(); // a CSV batch column can create new batches on the fly
    } catch (err) {
      setImportError(errText(err, 'Could not import CSV'));
    } finally {
      setImporting(false);
    }
  }

  async function handleAnalytics(e: React.FormEvent) {
    e.preventDefault();
    if (!analyticsBatchId) return;
    setAnalyticsError('');
    setAnalyticsLoading(true);
    setAnalytics(null);
    try {
      setAnalytics(await batchAttendanceAnalytics(analyticsBatchId));
    } catch (err) {
      setAnalyticsError(errText(err, 'Could not load analytics'));
    } finally {
      setAnalyticsLoading(false);
    }
  }

  async function handleDelete(id: string, studentName: string) {
    if (!confirm(`Delete ${studentName}? This also removes their attendance and test attempts.`)) return;
    try { await deleteStudent(id); setError(''); refresh(); }
    catch (err) { setError(errText(err, 'Could not delete student')); }
  }

  async function handleResetPassword(id: string) {
    const pw = prompt('New login PIN for this student (min 4 characters):');
    if (!pw) return;
    try { await setStudentPassword(id, pw); setError(''); alert('PIN updated.'); }
    catch (err) { setError(errText(err, 'Could not update PIN')); }
  }

  function startEdit(s: StudentOut) {
    setEditId(s.id); setEName(s.name); setEPhone(s.phone); setEParent(s.parent_phone || ''); setEBatch(s.batch_id || '');
    setEditError(''); setNotice('');
  }

  async function saveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editId) return;
    setEditError(''); setNotice(''); setEditSaving(true);
    try {
      // Institute teachers may only fix name + parent phone; the server 403s anything else.
      await updateStudent(editId, institute
        ? { name: eName, parent_phone: eParent.trim() || null }
        : { name: eName, phone: ePhone, parent_phone: eParent.trim() || null, batch_id: eBatch || null });
      setEditId(null); setNotice('Student updated.'); refresh();
    } catch (err) {
      setEditError(errText(err, 'Could not update student'));
    } finally { setEditSaving(false); }
  }

  async function handleParentPin(id: string) {
    const pin = prompt('Set a parent PIN for this student\u2019s parent view:');
    if (!pin) return;
    await setParentPin(id, pin);
    refresh();
  }

  return (
    <Layout>
      <h1>Students</h1>

      {institute && rosterLoaded && batches.length === 0 && (
        <EmptyState title="No batches assigned yet" hint="Ask your institute admin to assign you a batch. You'll see only the students and classes of the batches assigned to you." />
      )}

      {!institute && (<>
      <form onSubmit={handleAdd} className="card stack">
        <div className="hstack">
          <input required placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} style={{ flex: 2 }} />
          <input required placeholder="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} style={{ flex: 1 }} />
        </div>
        <div className="hstack" style={{ alignItems: 'center' }}>
          <select value={batchId} onChange={(e) => setBatchId(e.target.value)} style={{ flex: 1 }}>
            <option value="">No batch</option>
            {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
          <button type="button" className="btn-ghost btn-sm" onClick={() => setShowNewBatch((v) => !v)}>+ New batch</button>
          <input placeholder="Parent phone (optional)" value={parentPhone} onChange={(e) => setParentPhone(e.target.value)} style={{ flex: 1 }} />
        </div>
        {showNewBatch && (
          <div className="hstack">
            <input placeholder="e.g. Class 10 - Batch A" value={newBatchName} onChange={(e) => setNewBatchName(e.target.value)} />
            <button type="button" className="btn-sm" onClick={handleCreateBatch}>Create</button>
          </div>
        )}
        <input required placeholder="Login PIN for student" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p className="error">{error}</p>}
        <button type="submit" disabled={saving}>{saving ? 'Adding…' : 'Add student'}</button>
      </form>

      <form onSubmit={handleImport} className="card stack">
        <div className="hstack">
          <input
            type="file" accept=".csv,text/csv"
            onChange={(e) => setImportFile(e.target.files?.[0] || null)}
          />
          <button type="submit" disabled={importing || !importFile}>
            {importing ? 'Importing…' : 'Bulk import CSV'}
          </button>
        </div>
        <p style={{ margin: 0, color: 'var(--muted)', fontSize: 13 }}>
          Columns: name, phone, parent_phone (optional), batch (optional — a batch name; a
          new batch is created automatically if it doesn't match one you already have),
          password (optional — defaults to last 4 digits of phone).
        </p>
        {importError && <p className="error">{importError}</p>}
        {importResult && (
          <p style={{ margin: 0 }}>
            Added {importResult.created_count}, skipped {importResult.skipped_count}.
            {importResult.skipped.length > 0 && (
              <span style={{ display: 'block', color: 'var(--muted)', fontSize: 13 }}>
                {importResult.skipped.map((s) => `Row ${s.row} (${s.phone}): ${s.reason}`).join(' · ')}
              </span>
            )}
          </p>
        )}
      </form>
      {batches.length > 0 && (
        <div style={{ margin: '0 0 12px' }}>
          <button type="button" className="btn-ghost btn-sm" aria-expanded={showBatches} onClick={() => setShowBatches((v) => !v)}>
            {showBatches ? 'Hide batch settings' : `Rename or delete batches (${batches.length})`}
          </button>
          {showBatches && <BatchManager batches={batches} rename={renameBatch} remove={deleteBatch} onChanged={() => { refreshBatches(); refresh(); }} />}
        </div>
      )}
      </>)}

      {notice && <p className="ok" role="status">{notice}</p>}
      <h2>Roster{rosterFailed && students.length === 0 ? '' : ` (${students.length})`}</h2>
      {!rosterLoaded ? (
        <ListSkeleton />
      ) : students.length === 0 && rosterFailed ? (
        <ErrorState message="Could not load your students." onRetry={refresh} />
      ) : students.length === 0 ? (
        institute
          ? (batches.length > 0 ? <EmptyState title="No students in your batches yet" hint="Your institute admin adds students to the batches assigned to you." /> : null)
          : <EmptyState title="No students yet" hint="Add your first student with the form above, or bulk import a CSV." />
      ) : (
        students.map((s) => {
          const pend = (fees || []).filter((f) => f.student_id === s.id).reduce((sum, f) => sum + pendingOf(f), 0);
          const open = openId === s.id;
          return (
          <div className="card" key={s.id}>
            <div className="row">
              <div>
                <div>{s.name} <span style={{ color: 'var(--muted)', fontSize: 13 }}>{s.phone}</span></div>
                <p style={{ margin: '2px 0 0' }}>{s.batch_name || 'No batch'}</p>
              </div>
              <div className="hstack">
                {attendance[s.id] === null && (
                  <span className="badge badge-muted" title="No classes marked for this student yet" aria-label="Attendance: no classes marked yet">— attendance</span>
                )}
                {typeof attendance[s.id] === 'number' && (
                  <span className={`badge ${(attendance[s.id] as number) < 75 ? 'badge-muted' : ''}`}>
                    {attendance[s.id]}% attendance
                  </span>
                )}
                {!institute && fees && pend > 0 && <span className="badge badge-danger">₹{Math.round(pend).toLocaleString('en-IN')} pending</span>}
                <span className={`badge ${s.has_login ? '' : 'badge-muted'}`}>{s.has_login ? 'login active' : 'no login'}</span>
                <button className="btn-sm" aria-expanded={open} onClick={() => setOpenId(open ? null : s.id)}>{open ? 'Hide details' : 'View details'}</button>
                <button className="btn-ghost btn-sm" onClick={() => startEdit(s)}>Edit</button>
                <button className="btn-ghost btn-sm" onClick={() => handleParentPin(s.id)}>
                  {s.has_parent_login ? 'Reset parent PIN' : 'Set parent PIN'}
                </button>
                <button className="btn-ghost btn-sm" onClick={() => handleResetPassword(s.id)}>Reset PIN</button>
                {!institute && <button className="btn-ghost btn-sm" onClick={() => handleDelete(s.id, s.name)}>Delete</button>}
              </div>
            </div>
            {editId === s.id && (
              <form onSubmit={saveEdit} className="stack" style={{ marginTop: 10 }}>
                <div className="hstack">
                  <input required maxLength={120} aria-label="Name" value={eName} onChange={(e) => setEName(e.target.value)} style={{ flex: 2 }} />
                  {!institute && <input required aria-label="Phone" value={ePhone} onChange={(e) => setEPhone(e.target.value)} style={{ flex: 1 }} />}
                </div>
                <div className="hstack">
                  <input aria-label="Parent phone" placeholder="Parent phone (optional)" value={eParent} onChange={(e) => setEParent(e.target.value)} style={{ flex: 1 }} />
                  {!institute && (
                    <select aria-label="Batch" value={eBatch} onChange={(e) => setEBatch(e.target.value)} style={{ flex: 1 }}>
                      <option value="">No batch</option>
                      {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                    </select>
                  )}
                </div>
                {institute && <p style={{ margin: 0, color: 'var(--muted)', fontSize: 13 }}>Phone and batch are changed by your institute admin.</p>}
                {editError && <p className="error" role="alert">{editError}</p>}
                <div className="hstack">
                  <button type="submit" className="btn-sm" disabled={editSaving}>{editSaving ? 'Saving…' : 'Save'}</button>
                  <button type="button" className="btn-ghost btn-sm" onClick={() => setEditId(null)}>Cancel</button>
                </div>
              </form>
            )}
            {open && <StudentDetail student={s} fees={fees} showFees={!institute} />}
          </div>
          );
        })
      )}
      <h2>Batch attendance analytics</h2>
      <form onSubmit={handleAnalytics} className="card hstack">
        <select value={analyticsBatchId} onChange={(e) => setAnalyticsBatchId(e.target.value)} style={{ flex: 1 }}>
          <option value="">Select a batch…</option>
          {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select>
        <button type="submit" disabled={analyticsLoading || !analyticsBatchId}>
          {analyticsLoading ? 'Loading…' : 'View'}
        </button>
      </form>
      {analyticsError && <p className="error">{analyticsError}</p>}
      {analytics && (
        <div className="card stack">
          <p style={{ margin: 0 }}>
            {analytics.batch_name} — {analytics.student_count} student(s) · batch average {analytics.students.some((r) => r.total_classes > 0) ? `${analytics.batch_average_pct}%` : '—'}
          </p>
          {analytics.students.map((row) => (
            <div className="row" key={row.student_id}>
              <span>{row.student_name}</span>
              {row.total_classes === 0 ? (
                <span className="badge badge-muted" title="No classes marked yet">— (0/0)</span>
              ) : (
                <span className={`badge ${row.attendance_pct < 75 ? 'badge-muted' : ''}`}>
                  {row.attendance_pct}% ({row.present_count}/{row.total_classes})
                </span>
              )}
            </div>
          ))}
        </div>
      )}
    </Layout>
  );
}
