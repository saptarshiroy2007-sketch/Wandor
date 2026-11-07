import { Priority } from '../api/client';

/** Normal / Important choice for an announcement. `phoneAlerts` = is WhatsApp/SMS switched on for this account
 *  (null while unknown). Important always shows in the app; the phone part only happens when the switch is on,
 *  and only the platform admin can flip it, so the hint says what will really happen. */
export default function PriorityPicker({ id, value, onChange, phoneAlerts }: {
  id: string; value: Priority; onChange: (p: Priority) => void; phoneAlerts: boolean | null;
}) {
  return (
    <>
      <label htmlFor={id}>Priority</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value as Priority)}>
        <option value="normal">Normal: shows in the app</option>
        <option value="important">Important: also by WhatsApp / SMS</option>
      </select>
      {value === 'important' && phoneAlerts !== null && (
        <small className="prio-hint" role="note" style={{ display: 'block', margin: '4px 0 0', color: 'var(--muted)' }}>
          {phoneAlerts
            ? 'Also sent to the phones of the students and parents who can see this notice.'
            : 'Phone messages are not switched on for your account, so this will show in the app only.'}
        </small>
      )}
    </>
  );
}

export function ImportantBadge({ priority }: { priority?: string }) {
  return priority === 'important' ? <span className="badge badge-flag" style={{ marginRight: 6 }}>Important</span> : null;
}
