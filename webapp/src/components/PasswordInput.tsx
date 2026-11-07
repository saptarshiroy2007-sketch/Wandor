import { useState } from 'react';
import './ui.css';

interface Props extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'type'> {
  'aria-label': string;
}

/** Password / PIN field with a Show/Hide toggle (handy on phones, where mistyped PINs are common).
 *  Takes every normal input prop; the toggle is a real button so it works with keyboard and screen readers. */
export default function PasswordInput(props: Props) {
  const [shown, setShown] = useState(false);
  return (
    <div className="ui-pw">
      <input {...props} type={shown ? 'text' : 'password'} />
      <button
        type="button"
        className="ui-pw-toggle"
        onClick={() => setShown((s) => !s)}
        aria-label={shown ? 'Hide password' : 'Show password'}
        aria-pressed={shown}
      >
        {shown ? 'HIDE' : 'SHOW'}
      </button>
    </div>
  );
}
