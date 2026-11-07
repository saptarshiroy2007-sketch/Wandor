import { useEffect, useState } from 'react';
import { resendSignupCode } from '../api/client';
import { errText } from '../lib/errors';

const COOLDOWN_SECONDS = 60; // same as the server's per-number cooldown, so the button is never "armed" too early

/** "Send the code again" for the signup verify step. Counts down 60 s after a code goes out (the server refuses
 *  sooner anyway), and shows the server's own explanation when it declines (cooldown / hourly cap). */
export default function ResendCode({ role, phone, startCooldown = true, onResult }: {
  role: 'teacher' | 'institute_admin';
  phone: string;
  startCooldown?: boolean; // false when no code was just sent (e.g. arrived with a "wait a minute" notice)
  onResult?: (message: string, sent: boolean) => void;
}) {
  const [left, setLeft] = useState(startCooldown ? COOLDOWN_SECONDS : 0);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (left <= 0) return;
    const id = window.setTimeout(() => setLeft((n) => n - 1), 1000);
    return () => window.clearTimeout(id);
  }, [left]);

  async function resend() {
    setErr(''); setBusy(true);
    try {
      const res = await resendSignupCode(role, phone);
      onResult?.(res.message, res.sent !== false);
      setLeft(COOLDOWN_SECONDS);
    } catch (e) {
      setErr(errText(e, 'Could not send a new code'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ textAlign: 'center' }}>
      <button type="button" className="btn-ghost btn-sm" onClick={resend} disabled={busy || left > 0}>
        {busy ? 'Sending…' : left > 0 ? `Send the code again in ${left}s` : 'Send the code again'}
      </button>
      {err && <p className="error" style={{ marginTop: 8 }}>{err}</p>}
    </div>
  );
}
