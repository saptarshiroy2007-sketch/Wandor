import { useEffect, useState } from 'react';
import { getInstitute, updateInstitute, listInstituteTeachers, createTeacher, deleteTeacher, setTeacherBatches, listInstituteBatches, createInstituteBatch, renameInstituteBatch, deleteInstituteBatch, BatchOut } from '../api/client';
import { Link, useLocation } from 'react-router-dom';
import Layout from '../components/Layout';
import BatchManager from '../components/BatchManager';
import InstituteOverview from '../components/InstituteOverview';
import { ListSkeleton, EmptyState, ErrorState } from '../components/ListState';
import { errText } from '../lib/errors';

interface InstituteOut {
  id: string; name: string; owner_phone: string; plan: string; created_at: string;
}

interface TeacherOut {
  id: string; name: string; phone: string; batches?: BatchOut[];
}

export default function InstituteDashboard() {
  const [institute, setInstitute] = useState<InstituteOut | null>(null);
  const [nameDraft, setNameDraft] = useState('');
  const [savingName, setSavingName] = useState(false);

  const [teachers, setTeachers] = useState<TeacherOut[]>([]);
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [newBatchIds, setNewBatchIds] = useState<string[]>([]);
  const [batches, setBatches] = useState<BatchOut[]>([]);
  const [batchName, setBatchName] = useState('');
  const [batchError, setBatchError] = useState('');
  const [listError, setListError] = useState('');
  const [teachersLoaded, setTeachersLoaded] = useState(false);
  const [teachersFailed, setTeachersFailed] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editIds, setEditIds] = useState<string[]>([]);

  const toggle = (ids: string[], id: string) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);

  function refresh() {
    getInstitute().then((inst) => { setInstitute(inst); setNameDraft(inst.name); });
    listInstituteTeachers().then((t) => { setTeachers(t); setTeachersFailed(false); }).catch(() => setTeachersFailed(true)).finally(() => setTeachersLoaded(true));
    listInstituteBatches().then(setBatches).catch(() => {});
  }

  useEffect(refresh, []);

  // Sidebar entries (Teachers, Batches) and the quick actions are #hash anchors on this page.
  const loc = useLocation();
  useEffect(() => {
    if (!loc.hash) { window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
    document.getElementById(loc.hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [loc.hash, teachersLoaded]);

  async function handleSaveName(e: React.FormEvent) {
    e.preventDefault();
    setSavingName(true);
    try {
      const updated = await updateInstitute(nameDraft);
      setInstitute(updated);
    } finally {
      setSavingName(false);
    }
  }

  async function handleAddTeacher(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setSaving(true);
    try {
      await createTeacher({ name, phone, password, batch_ids: newBatchIds });
      setName(''); setPhone(''); setPassword(''); setNewBatchIds([]);
      refresh();
    } catch (err) {
      setError(errText(err, 'Could not add teacher'));
    } finally {
      setSaving(false);
    }
  }

  async function handleRemoveTeacher(id: string) {
    if (!confirm('Remove this teacher?')) return;
    setListError('');
    try { await deleteTeacher(id); } catch (err) { setListError(errText(err, 'Could not remove teacher')); }
    refresh();
  }

  async function handleAddBatch(e: React.FormEvent) {
    e.preventDefault();
    setBatchError('');
    try { await createInstituteBatch(batchName.trim()); setBatchName(''); refresh(); }
    catch (err) { setBatchError(errText(err, 'Could not create batch')); }
  }

  async function handleSaveBatches(teacherId: string) {
    setListError('');
    try { await setTeacherBatches(teacherId, editIds); setEditingId(null); refresh(); }
    catch (err) { setListError(errText(err, 'Could not update batches')); }
  }

  return (
    <Layout>
      <InstituteOverview instituteName={institute?.name || null} />
      <div className="section-heading" id="profile"><div><span className="eyebrow">INSTITUTE PROFILE</span><h2>Workspace details</h2></div></div>

      {institute && (
        <form onSubmit={handleSaveName} className="card stack">
          <div>
            <label>Institute name</label>
            <input value={nameDraft} onChange={(e) => setNameDraft(e.target.value)} />
          </div>
          <p style={{ margin: 0 }}>
            Owner phone: {institute.owner_phone} · Plan: <span className="badge">{institute.plan}</span> <Link to="/billing">Manage plan</Link>
          </p>
          <button type="submit" disabled={savingName || nameDraft === institute.name}>
            {savingName ? 'Saving…' : 'Save'}
          </button>
        </form>
      )}

      <div className="section-heading" id="batches"><div><span className="eyebrow">ORGANISE LEARNING</span><h2>Batches ({batches.length})</h2></div></div>
      <form onSubmit={handleAddBatch} className="card hstack">
        <input required maxLength={100} placeholder="New batch name" value={batchName} onChange={(e) => setBatchName(e.target.value)} style={{ flex: 1 }} />
        <button type="submit">Add batch</button>
      </form>
      {batchError && <p className="error">{batchError}</p>}
      <BatchManager batches={batches} rename={renameInstituteBatch} remove={deleteInstituteBatch} onChanged={refresh} />

      <div className="section-heading" id="add-teacher"><div><span className="eyebrow">GROW YOUR TEAM</span><h2>Add a teacher</h2></div></div>
      <form onSubmit={handleAddTeacher} className="card stack">
        <div className="hstack">
          <input required placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} style={{ flex: 2 }} />
          <input required placeholder="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} style={{ flex: 1 }} />
        </div>
        <input required placeholder="Login password for teacher" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
        {batches.length > 0 && (
          <div>
            <label>Batches this teacher can see and teach (they see nothing else)</label>
            {batches.map((b) => (
              <label key={b.id} className="omr-option" style={{ padding: '4px 0' }}>
                <input type="checkbox" checked={newBatchIds.includes(b.id)} onChange={() => setNewBatchIds(toggle(newBatchIds, b.id))} />
                <span className="omr-bubble square" /> {b.name}
              </label>
            ))}
          </div>
        )}
        {error && <p className="error">{error}</p>}
        <button type="submit" disabled={saving}>{saving ? 'Adding…' : 'Add teacher'}</button>
      </form>

      <div className="section-heading" id="teachers"><div><span className="eyebrow">YOUR PEOPLE</span><h2>Teachers ({teachers.length})</h2></div></div>
      {listError && <p className="error">{listError}</p>}
      {!teachersLoaded ? (
        <ListSkeleton rows={2} />
      ) : teachers.length === 0 && teachersFailed ? (
        <ErrorState message="Could not load your teachers." onRetry={refresh} />
      ) : teachers.length === 0 ? (
        <EmptyState title="No teachers yet" hint="Add a teacher with the form above and assign them to batches." />
      ) : (
        teachers.map((t) => (
          <div className="card row" key={t.id}>
            <div>
              <div>{t.name} <span style={{ color: 'var(--muted)', fontSize: 13 }}>{t.phone}</span></div>
              <p style={{ margin: '2px 0 0', fontSize: 13 }}>
                Batches: {t.batches && t.batches.length ? t.batches.map((b) => b.name).join(', ') : 'none assigned'}
              </p>
              {editingId === t.id && (
                <div style={{ marginTop: 8 }}>
                  {batches.map((b) => (
                    <label key={b.id} className="omr-option" style={{ padding: '4px 0' }}>
                      <input type="checkbox" checked={editIds.includes(b.id)} onChange={() => setEditIds(toggle(editIds, b.id))} />
                      <span className="omr-bubble square" /> {b.name}
                    </label>
                  ))}
                  <div className="hstack" style={{ marginTop: 6 }}>
                    <button className="btn-sm" onClick={() => handleSaveBatches(t.id)}>Save</button>
                    <button className="btn-ghost btn-sm" onClick={() => setEditingId(null)}>Cancel</button>
                  </div>
                </div>
              )}
            </div>
            <div className="hstack">
              {editingId !== t.id && (
                <button className="btn-ghost btn-sm" onClick={() => { setEditingId(t.id); setEditIds((t.batches || []).map((b) => b.id)); }}>Assign batches</button>
              )}
              <button className="btn-ghost btn-sm" onClick={() => handleRemoveTeacher(t.id)}>Remove</button>
            </div>
          </div>
        ))
      )}
    </Layout>
  );
}
