import { useState } from 'react';
import LoadingScreen from '../components/LoadingScreen';
import PasswordInput from '../components/PasswordInput';
import SessionNotice from '../components/SessionNotice';
import { Link, useNavigate } from 'react-router-dom';
import { studentLogin, AccountChoiceError } from '../api/client';
import { errStatus, errText } from '../lib/errors';

export default function StudentLogin() {
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [choices, setChoices] = useState<{ student_id: string; label: string }[] | null>(null);
  const navigate = useNavigate();

  async function handleSubmit(e: React.FormEvent, studentId?: string) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await studentLogin(phone, password, studentId);
      navigate('/home');
    } catch (err) {
      if (err instanceof AccountChoiceError) { setChoices(err.choices); return; }
      // 429 = per-IP rate limit OR this phone is locked after too many wrong tries; the server's own message says which and for how long.
      if (errStatus(err) === 429) { setError(errText(err, 'Too many attempts. Please wait a minute and try again.')); return; }
      // Covers both wrong credentials AND a student whose login was never activated
      // (hashed_password is null until a teacher sets one via POST /students or
      // POST /students/{id}/set-password) - same 401 either way, so same message.
      setError('Wrong phone number or PIN. If you\u2019ve never logged in before, ask your teacher to set your PIN.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page" style={{ maxWidth: 360, paddingTop: '15vh' }}>
      {loading && <LoadingScreen messages={['Checking your PIN…', 'Opening your desk…', 'Fetching your tests…']} />}
      <div className="brand" style={{ justifyContent: 'center', marginBottom: 4 }}>
        <span className="brand-mark">W</span>
        <span className="brand-word" style={{ fontSize: 26 }}>Wandor</span>
      </div>
      <p>Student login</p>
      <SessionNotice />
      <form onSubmit={handleSubmit} className="card stack">
        <input type="tel" inputMode="tel" autoComplete="tel" aria-label="Phone" placeholder="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} />
        <PasswordInput aria-label="PIN" autoComplete="current-password" placeholder="PIN" value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p className="error">{error}</p>}
        <button type="submit">Log in</button>
      </form>
      {choices && (
        <div className="card stack">
          <p style={{ margin: 0 }}>More than one account uses this number and PIN. Which one is yours?</p>
          {choices.map((c) => (
            <button key={c.student_id} type="button" className="btn-ghost" onClick={(e) => handleSubmit(e, c.student_id)}>{c.label}</button>
          ))}
        </div>
      )}
      <p className="hstack" style={{ justifyContent: 'center', marginTop: 16 }}>
        <Link to="/forgot-password?role=student">Forgot password?</Link>
      </p>
      <p className="hstack" style={{ justifyContent: 'center', marginTop: 4 }}>
        <Link to="/login">Teacher login</Link> · <Link to="/parent-login">Parent login</Link>
      </p>
    </div>
  );
}
