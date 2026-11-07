import { useState } from 'react';
import LoadingScreen from '../components/LoadingScreen';
import PasswordInput from '../components/PasswordInput';
import SessionNotice from '../components/SessionNotice';
import { Link, useNavigate } from 'react-router-dom';
import { login } from '../api/client';
import { errStatus, errText } from '../lib/errors';

export default function Login() {
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await login(phone, password);
      navigate('/');
    } catch (err) {
      if (errStatus(err) === 403) {
        // Phone not verified yet - the backend already fired a fresh OTP as part of
        // this same 403, so land straight on the code-entry step rather than making
        // them retype name/password into the signup form again.
        navigate(`/teacher-signup?verify=1&phone=${encodeURIComponent(phone)}`, { state: { notice: errText(err, '') } }); // the server says whether a new code really went out
        return;
      }
      // 429 = per-IP rate limit OR this phone is locked after too many wrong tries; the server's text says how long and what to do.
      if (errStatus(err) === 429) { setError(errText(err, 'Too many attempts. Please wait a minute and try again.')); return; }
      setError('Wrong phone number or password');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page" style={{ maxWidth: 360, paddingTop: '15vh' }}>
      {loading && <LoadingScreen messages={['Checking your details…', 'Opening your classroom…', 'Gathering today’s classes…']} />}
      <div className="brand" style={{ justifyContent: 'center', marginBottom: 4 }}>
        <span className="brand-mark">W</span>
        <span className="brand-word" style={{ fontSize: 26 }}>Wandor</span>
      </div>
      <p>Teacher login</p>
      <SessionNotice />
      <form onSubmit={handleSubmit} className="card stack">
        <input type="tel" inputMode="tel" autoComplete="tel" aria-label="Phone" placeholder="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} />
        <PasswordInput aria-label="Password" autoComplete="current-password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p className="error">{error}</p>}
        <button type="submit">Log in</button>
      </form>
      <p className="hstack" style={{ justifyContent: 'center', marginTop: 16 }}>
        <Link to="/forgot-password?role=teacher">Forgot password?</Link>
      </p>
      <p className="hstack" style={{ justifyContent: 'center', marginTop: 4 }}>
        <Link to="/student-login">Student login</Link> · <Link to="/parent-login">Parent login</Link>
      </p>
      <p className="hstack" style={{ justifyContent: 'center', marginTop: 4 }}>
        <Link to="/teacher-signup">New teacher? Sign up</Link>
      </p>
    </div>
  );
}
