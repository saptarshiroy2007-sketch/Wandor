import { useEffect, useState } from 'react';
import './loading.css';

const WORD = 'WANDOR'.split('');
const DEFAULT_MESSAGES = ['Checking your details…', 'Getting things ready…'];

/** Full-screen loader shown while a login request is in flight. Cycles through `messages` every
 *  2 s, and after `slowAfterSeconds` explains the wait (the free-tier server sleeps when idle, so the
 *  first login after a quiet spell can take several seconds). Respects prefers-reduced-motion. */
export default function LoadingScreen({
  messages = DEFAULT_MESSAGES,
  slowAfterSeconds = 6,
  inline = false,
}: { messages?: string[]; slowAfterSeconds?: number; inline?: boolean }) {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, []);

  const step = Math.floor(elapsed / 2);
  const message = messages[step % messages.length];

  // Compact version for a card, table or panel that is still loading: same animated mark, no full-screen cover.
  if (inline) {
    return (
      <div className="ld-inline" role="status" aria-live="polite" aria-busy="true">
        <div className="ld-stage" aria-hidden="true">
          <div className="ld-ring"><span className="ld-dot" /></div>
          <div className="ld-mark">W</div>
        </div>
        <p className="ld-msg" key={step}>{message}</p>
      </div>
    );
  }

  return (
    <div className="ld-overlay" role="status" aria-live="polite" aria-busy="true">
      <div className="ld-stage" aria-hidden="true">
        <div className="ld-ring"><span className="ld-dot" /></div>
        <div className="ld-mark">W</div>
      </div>
      <div className="ld-word" aria-hidden="true">
        {WORD.map((ch, i) => (
          <span key={i} className="ld-letter" style={{ animationDelay: `${i * 0.12}s` }}>{ch}</span>
        ))}
      </div>
      <div className="ld-ticks" aria-hidden="true">
        {[0, 1, 2, 3, 4].map((i) => (
          <span key={i} className="ld-tick" style={{ animationDelay: `${i * 0.28}s` }} />
        ))}
      </div>
      <p className="ld-msg" key={step}>{message}</p>
      {elapsed >= slowAfterSeconds && (
        <p className="ld-slow">Waking the server. The first load after a quiet spell can take a few seconds.</p>
      )}
    </div>
  );
}
