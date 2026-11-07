/**
 * One place that understands what an API failure looks like, so no screen has to type its catch variable
 * as `any` and dig through `err.response.data.detail` by hand.
 *
 * The API (FastAPI) fails with `{ detail: ... }`, where detail is:
 *   - a string                       -> a message written for people ("Too many wrong attempts. Try again in 15 minutes...")
 *   - an array of { msg, loc, ... }  -> request validation (422)
 *   - an object                      -> structured data, e.g. the 409 "pick an account" choices
 * Putting a raw array or object into React state and rendering it crashes the screen, which several catch
 * blocks used to risk (`setError(err?.response?.data?.detail || '...')`). errText always returns a string.
 */
type ApiFailure = { response?: { status?: number; data?: { detail?: unknown } }; message?: unknown };

const asFailure = (e: unknown): ApiFailure => (typeof e === 'object' && e !== null ? (e as ApiFailure) : {});

/** HTTP status of a failed API call, or undefined for network errors and anything that isn't one. */
export const errStatus = (e: unknown): number | undefined => asFailure(e).response?.status;

/** The server's message as plain text, or null when it didn't send one we can show. */
export function errDetail(e: unknown): string | null {
  const d = asFailure(e).response?.data?.detail;
  if (typeof d === 'string' && d.trim()) return d;
  if (Array.isArray(d)) {
    const parts = d
      .map((x) => (typeof x === 'string' ? x : typeof x === 'object' && x !== null && 'msg' in x ? String((x as { msg: unknown }).msg) : ''))
      .filter(Boolean);
    if (parts.length) return parts.join('; ');
  }
  return null;
}

/** Message to show a person: the server's own text if it sent one, otherwise `fallback`. Always a string. */
export const errText = (e: unknown, fallback: string): string => errDetail(e) ?? fallback;
