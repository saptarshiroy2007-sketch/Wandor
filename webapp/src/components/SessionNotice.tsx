import { useSearchParams } from 'react-router-dom';
import './ui.css';

/** Shown on a login page when the 401 interceptor sent the user here with ?expired=1. */
export default function SessionNotice() {
  const [params] = useSearchParams();
  if (params.get('expired') !== '1') return null;
  return <p className="ui-notice" role="status">Your session expired. Please log in again.</p>;
}
