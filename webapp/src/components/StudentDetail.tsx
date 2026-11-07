import { useEffect, useState } from 'react';
import { studentAttendanceSummary, studentTests, type FeeRecordDetail, type StudentTestResult } from '../api/client';
import { fmtDate, parseUtc } from '../lib/money';
import './teacher-dash.css';

const rupees = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`;

export const pendingOf = (f: FeeRecordDetail) => (f.is_paid ? 0 : Math.max(0, f.amount_due - f.amount_paid));

function feeStatus(f: FeeRecordDetail): { label: string; cls: string } {
  if (f.is_paid) return { label: 'Paid', cls: 'ok' };
  const overdue = +parseUtc(f.due_date) < Date.now();
  if (f.amount_paid > 0) return { label: overdue ? 'Partial · overdue' : 'Partial', cls: 'warn' };
  return overdue ? { label: 'Overdue', cls: 'bad' } : { label: 'Due', cls: '' };
}

interface Props {
  student: { id: string; name: string; phone: string; parent_phone?: string | null; batch_name?: string | null };
  fees: FeeRecordDetail[] | null; // all of the teacher's fee records; null = could not load
  showFees?: boolean; // false for an institute teacher: fees are the institute admin's (default true)
}

/** One student's attendance, test performance and fees, for the teacher. */
export default function StudentDetail({ student, fees, showFees = true }: Props) {
  const [att, setAtt] = useState<{ total_classes: number; present_count: number; attendance_pct: number } | null | 'err'>(null);
  const [tests, setTests] = useState<StudentTestResult[] | null | 'err'>(null);

  useEffect(() => {
    let alive = true;
    studentAttendanceSummary(student.id).then((a) => alive && setAtt(a)).catch(() => alive && setAtt('err'));
    studentTests(student.id).then((t) => alive && setTests(t)).catch(() => alive && setTests('err'));
    return () => { alive = false; };
  }, [student.id]);

  const mine = (fees || []).filter((f) => f.student_id === student.id)
    .sort((a, b) => +parseUtc(b.due_date) - +parseUtc(a.due_date));
  const pending = mine.reduce((s, f) => s + pendingOf(f), 0);

  const graded = Array.isArray(tests) ? tests.filter((t) => t.score !== null && !!t.max_score) : [];
  const pcts = graded.map((t) => ((t.score as number) / (t.max_score as number)) * 100);
  const avg = pcts.length ? Math.round(pcts.reduce((a, b) => a + b, 0) / pcts.length) : null;

  return (
    <div className="sd">
      <div className="sd-grid">
        <section className="sd-block">
          <h3>Attendance</h3>
          {att === null ? <div className="td-skel" /> : att === 'err' ? <p className="td-empty">Could not load attendance.</p> : att.total_classes === 0 ? (
            <p className="td-empty">No classes marked for this student yet.</p>
          ) : (
            <>
              <div className="sd-big">{att.attendance_pct}%</div>
              <div className="sd-meter" aria-hidden="true"><i style={{ width: `${att.attendance_pct}%` }} className={att.attendance_pct < 75 ? 'low' : ''} /></div>
              <p className="sd-sub">Present in {att.present_count} of {att.total_classes} classes{att.attendance_pct < 75 ? ' · below 75%' : ''}</p>
            </>
          )}
        </section>

        <section className="sd-block">
          <h3>Performance</h3>
          {tests === null ? <div className="td-skel" /> : tests === 'err' ? <p className="td-empty">Could not load test results.</p> : tests.length === 0 ? (
            <p className="td-empty">No tests submitted yet.</p>
          ) : (
            <>
              <div className="sd-big">{avg === null ? '—' : `${avg}%`}<span className="sd-unit"> average</span></div>
              <ul className="sd-list">
                {tests.slice(0, 6).map((t) => {
                  const waiting = t.score === null || !t.max_score;
                  return (
                    <li key={t.id}>
                      <span className="sd-li-main">{t.test_title}<small>{fmtDate(t.submitted_at)}{t.is_flagged ? ` · left app ${t.flag_count}×` : ''}</small></span>
                      <span className="sd-pill">{waiting ? 'awaiting grade' : `${t.score}/${t.max_score}`}</span>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </section>

        {showFees && (
        <section className="sd-block">
          <h3>Fees</h3>
          {fees === null ? <p className="td-empty">Could not load fees.</p> : mine.length === 0 ? (
            <p className="td-empty">No fees have been set for this student.</p>
          ) : (
            <>
              <div className={`sd-big ${pending > 0 ? 'bad' : 'ok'}`}>{pending > 0 ? rupees(pending) : 'All paid'}{pending > 0 && <span className="sd-unit"> pending</span>}</div>
              <ul className="sd-list">
                {mine.slice(0, 6).map((f) => {
                  const st = feeStatus(f);
                  return (
                    <li key={f.id}>
                      <span className="sd-li-main">{f.description || 'Fee'}<small>due {fmtDate(f.due_date)} · {rupees(f.amount_paid)} of {rupees(f.amount_due)} paid</small></span>
                      <span className={`sd-pill ${st.cls}`}>{st.label}</span>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </section>
        )}
      </div>
      <p className="sd-contact">{student.batch_name || 'No batch'} · {student.phone}{student.parent_phone ? ` · parent ${student.parent_phone}` : ''}</p>
    </div>
  );
}
