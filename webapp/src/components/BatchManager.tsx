import { useState } from 'react';
import type { BatchOut } from '../api/client';
import { errText } from '../lib/errors';

/** Rename / delete for a list of batches. The owner (freelancer or institute admin) passes the
 *  two API calls, so the same UI serves both. The server enforces every rule (a batch with
 *  classes can't be deleted: its message is shown as-is). */
export default function BatchManager({ batches, rename, remove, onChanged }: {
  batches: BatchOut[];
  rename: (id: string, name: string) => Promise<unknown>;
  remove: (id: string) => Promise<unknown>;
  onChanged: () => void;
}) {
  const [editId, setEditId] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  if (batches.length === 0) return null;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!editId || !name.trim()) return;
    setError(''); setBusy(true);
    try { await rename(editId, name.trim()); setEditId(null); onChanged(); }
    catch (err) { setError(errText(err, 'Could not rename batch')); }
    finally { setBusy(false); }
  }

  async function del(b: BatchOut) {
    if (!confirm(`Delete batch "${b.name}"? Its students and tests stay but become "no batch", and notices written only for this batch are removed.`)) return;
    setError('');
    try { await remove(b.id); onChanged(); }
    catch (err) { setError(errText(err, 'Could not delete batch')); }
  }

  return (
    <div className="card stack" aria-label="Manage batches">
      {batches.map((b) => (
        <div className="row" key={b.id}>
          {editId === b.id ? (
            <form onSubmit={save} className="hstack" style={{ flex: 1 }}>
              <input required maxLength={100} aria-label="Batch name" value={name} autoFocus
                onChange={(e) => setName(e.target.value)} style={{ flex: 1 }} />
              <button type="submit" className="btn-sm" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button>
              <button type="button" className="btn-ghost btn-sm" onClick={() => { setEditId(null); setError(''); }}>Cancel</button>
            </form>
          ) : (
            <>
              <span>{b.name}</span>
              <div className="hstack">
                <button className="btn-ghost btn-sm" onClick={() => { setEditId(b.id); setName(b.name); setError(''); }}>Rename</button>
                <button className="btn-ghost btn-sm" onClick={() => del(b)}>Delete</button>
              </div>
            </>
          )}
        </div>
      ))}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}
