import { useEffect, useState } from 'react';
import { listClasses, listStudents, markAttendance, getClassAttendance } from '../api/client';
import Layout from '../components/Layout';
import { parseUtc } from '../lib/money';
import { errText } from '../lib/errors';

interface ClassSession { id: string; batch_id: string; batch_name: string; subject: string; start_time: string; status: string; }
interface StudentOut { id: string; name: string; phone: string; batch_id?: string | null; batch_name?: string | null; }

export default function MarkAttendance() {
  const [classes, setClasses] = useState<ClassSession[]>([]);
  const [classId, setClassId] = useState('');
  const [students, setStudents] = useState<StudentOut[]>([]);
  type Mark = 'present' | 'late' | 'absent';
  const [marks, setMarks] = useState<Record<string, Mark>>({});
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => { listClasses().then(setClasses); }, []);
  useEffect(() => { setError(''); }, [classId]);

  const selected = classes.find((c) => c.id === classId);

  useEffect(() => {
    if (!selected) { setStudents([]); return; }
    setSaved(false);
    listStudents(selected.batch_id).then(async (roster) => {
      setStudents(roster);
      const existing = await getClassAttendance(classId).catch(() => []);
      const next: Record<string, Mark> = {};
      roster.forEach((s: StudentOut) => { next[s.id] = 'present'; });
      existing.forEach((r) => { next[r.student_id] = !r.present ? 'absent' : r.late ? 'late' : 'present'; });
      setMarks(next);
    });
  }, [classId]);

  async function handleSave() {
    setSaving(true);
    setError('');
    try {
      await markAttendance(classId, students.map((s) => ({ student_id: s.id, present: marks[s.id] !== 'absent', late: marks[s.id] === 'late' })));
      setSaved(true);
    } catch (err) {
      setError(errText(err, 'Could not save attendance'));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Layout>
      <h1>Attendance</h1>

      <div className="card">
        <label>Class session</label>
        <select value={classId} onChange={(e) => setClassId(e.target.value)}>
          <option value="">Select a class…</option>
          {classes
            .filter((c) => c.status !== 'cancelled' && +parseUtc(c.start_time) <= Date.now())
            .slice()
            .sort((a, b) => +parseUtc(b.start_time) - +parseUtc(a.start_time))
            .map((c) => (
              <option key={c.id} value={c.id}>
                {c.subject} — {c.batch_name} — {parseUtc(c.start_time).toLocaleDateString()}
              </option>
            ))}
        </select>
      </div>

      {selected && (
        <>
          <div className="hstack" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
            <h2 style={{ margin: 0 }}>{selected.batch_name} ({students.length})</h2>
            {students.length > 0 && <button type="button" className="btn-ghost btn-sm" onClick={() => { setSaved(false); setMarks(Object.fromEntries(students.map((s) => [s.id, 'present' as Mark]))); }}>Mark all present</button>}
          </div>
          {students.length === 0 ? (
            <p className="empty">No students in this batch.</p>
          ) : (
            <div className="stack">
              {students.map((s) => (
                <div key={s.id} className="card row" style={{ margin: 0 }}>
                  <span>{s.name}</span>
                  <div className="att-seg" role="radiogroup" aria-label={`Attendance for ${s.name}`}>
                    {(['present', 'late', 'absent'] as Mark[]).map((m) => (
                      <button key={m} type="button" role="radio" aria-checked={marks[s.id] === m}
                        className={`att-opt ${m} ${marks[s.id] === m ? 'on' : ''}`}
                        onClick={() => { setSaved(false); setMarks((prev) => ({ ...prev, [s.id]: m })); }}>
                        {m === 'present' ? 'Present' : m === 'late' ? 'Late' : 'Absent'}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
          {students.length > 0 && (
            <div className="hstack" style={{ marginTop: 12 }}>
              <button onClick={handleSave} disabled={saving}>{saving ? 'Saving…' : 'Save attendance'}</button>
              {error && <span className="error">{error}</span>}
              {saved && <span style={{ color: 'var(--accent)', fontSize: 13 }}>Saved.</span>}
            </div>
          )}
        </>
      )}
    </Layout>
  );
}
