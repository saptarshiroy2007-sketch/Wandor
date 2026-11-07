import { ReactNode, useCallback, useEffect, useRef, useState } from 'react';
import './ui.css';

/** Placeholder cards while a list is loading, so the screen does not flash "No X yet." first. */
export function ListSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div role="status" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div className="card ui-skel-card" key={i} aria-hidden="true">
          <div className="ui-skel-line long" />
          <div className="ui-skel-line short" />
        </div>
      ))}
    </div>
  );
}

/** Empty list message with an optional hint and action (a Link/button passed as children). */
export function EmptyState({ title, hint, children }: { title: string; hint?: string; children?: ReactNode }) {
  return (
    <div className="ui-empty">
      <strong>{title}</strong>
      {hint && <span>{hint}</span>}
      {children && <div>{children}</div>}
    </div>
  );
}

/**
 * Shown INSTEAD of "No X yet" when a list failed to load. An empty list and a failed load look the same
 * to a person (a blank screen), and "No fees yet" is a lie when the real answer is "the network dropped".
 * Only show it while there is nothing to display: a failed background refresh must not wipe a list that
 * already loaded.
 */
export function ErrorState({ message = 'Could not load this.', onRetry }: { message?: string; onRetry: () => void }) {
  const [busy, setBusy] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  function retry() {
    setBusy(true);
    onRetry();
    timer.current = window.setTimeout(() => setBusy(false), 1200); // visible feedback even if it fails again fast
  }
  return (
    <div className="ui-empty ui-error" role="alert">
      <strong>{message}</strong>
      <span>Check your connection and try again.</span>
      <div><button type="button" className="btn btn-sm" onClick={retry} disabled={busy}>{busy ? 'Trying…' : 'Try again'}</button></div>
    </div>
  );
}

/**
 * Remembers which lists on a screen failed to load. `set(name, failed)` from each loader's then/catch,
 * `failed[name]` when rendering, and `retry` + `tick` to re-run a screen's load effect (add `tick` to its deps).
 */
export function useLoadErrors() {
  const [failed, setFailed] = useState<Record<string, boolean>>({});
  const [tick, setTick] = useState(0);
  const set = useCallback((name: string, value: boolean) => {
    setFailed((f) => (!!f[name] === value ? f : { ...f, [name]: value }));
  }, []);
  const retry = useCallback(() => setTick((t) => t + 1), []);
  return { failed, set, tick, retry };
}
