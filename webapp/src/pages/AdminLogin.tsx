import ThemeToggle from '../components/ThemeToggle';
import { useState } from 'react';
import LoadingScreen from '../components/LoadingScreen';
import PasswordInput from '../components/PasswordInput';
import SessionNotice from '../components/SessionNotice';
import { useNavigate } from 'react-router-dom';
import { adminLogin } from '../api/client';
import { errDetail, errStatus } from '../lib/errors';

export default function AdminLogin() {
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
      await adminLogin(phone, password);
      navigate('/admin');
    } catch (err) {
      const status = errStatus(err);
      if (status === 429) setError('Too many attempts. Try again in a minute.');
      else if (status === 401) setError('Wrong phone number or password');
      else if (errDetail(err)) setError(errDetail(err) as string);
      else if (status === undefined) setError('Could not reach the server. Try again.');
      else setError('Something went wrong. Try again.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page" style={{ maxWidth: 360, paddingTop: '15vh' }}>
      {loading && <LoadingScreen messages={['Checking your credentials…', 'Opening the control room…']} />}
      <div style={{ position: 'fixed', top: 12, right: 12 }}><ThemeToggle /></div>
      <div className="brand" style={{ justifyContent: 'center', marginBottom: 4 }}>
        <span className="brand-mark">W</span>
        <span className="brand-word" style={{ fontSize: 26 }}>Wandor</span>
      </div>
      <p>Platform admin login</p>
      <SessionNotice />
      <form onSubmit={handleSubmit} className="card stack">
        <input type="tel" inputMode="tel" autoComplete="tel" aria-label="Phone" placeholder="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} />
        <PasswordInput aria-label="Password" autoComplete="current-password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p className="error">{error}</p>}
        <button type="submit">Log in</button>
      </form>
    </div>
  );
}
