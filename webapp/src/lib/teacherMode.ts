import { useEffect, useState } from 'react';
import { getRole, getTeacherMode, refreshTeacherMode, type TeacherMode } from '../api/client';

/** Role-aware teacher UI (roles plan). `institute` = the teacher belongs to an institute: assigned
 *  batches only, no fees/billing, no add/delete students, no batch management. A freelancer gets
 *  everything. Starts from the value cached at login and refreshes from /auth/me. UI hint only: the
 *  backend enforces every rule, so a stale value can never grant access. */
export function useTeacherMode(): TeacherMode {
  const [mode, setMode] = useState<TeacherMode>(() => getTeacherMode());
  useEffect(() => {
    if (getRole() !== 'teacher') return;
    let alive = true;
    refreshTeacherMode().then((m) => alive && setMode(m)).catch(() => {});
    return () => { alive = false; };
  }, []);
  return mode;
}
