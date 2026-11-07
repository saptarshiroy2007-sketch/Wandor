/** Money from the API is integer paise; format it without float surprises. */
export const inrPaise = (paise: number) =>
  `₹${(paise / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/** The database stores naive UTC and some API fields come back without a trailing "Z" (others
 *  with one). `new Date("2026-11-05T10:00:00")` would read that as LOCAL time, so every API
 *  timestamp goes through this: a string with no zone designator is treated as UTC. */
export function parseUtc(iso: string): Date {
  return new Date(/(Z|[+-]\d\d:?\d\d)$/i.test(iso) ? iso : iso + 'Z');
}

export const fmtDate = (iso: string | null | undefined) =>
  iso ? parseUtc(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '';

// ---- Rupees vs paise (F7) ----
// The API speaks two dialects: billing is integer paise (`*_paise`, see inrPaise above); fees come back as
// float rupees (`amount_due`, `amount_paid`) and a part-payment `amount` is sent as float rupees. The server
// already does its own maths in integer paise. So in the browser the rule is: do every comparison and
// subtraction in WHOLE paise (never `15.1 - 5.05 === 10.05`), and convert to rupees only to display or to
// fill the API field that is defined in rupees. These are the only functions that cross the boundary.

/** Float rupees from the API -> whole paise. */
export const rupeesToPaise = (rupees: number): number => Math.round(rupees * 100);

/** Whole paise -> rupees, for display or for an API field defined in rupees. */
export const paiseToRupees = (paise: number): number => paise / 100;

/** Rupee amount from the API, shown as ₹1,234.5 (up to 2 decimals). Billing amounts in paise use inrPaise. */
export const inrRupees = (rupees: number): string =>
  `₹${rupees.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;

/** Same, always with 2 decimals (receipts). */
export const inrRupeesFixed = (rupees: number): string =>
  `₹${rupees.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/**
 * What a person typed into an amount box, as whole paise. Accepts "500", "499.5", "1,200.25"; returns null
 * for anything else, including 3+ decimals ("10.555") that could never be charged exactly. Digit-by-digit,
 * no floating point, so "19.99" is exactly 1999.
 */
export function parseRupeesToPaise(text: string): number | null {
  const t = text.trim().replace(/,/g, '');
  if (!/^\d+(\.\d{1,2})?$/.test(t)) return null;
  const [whole, frac = ''] = t.split('.');
  return Number(whole) * 100 + Number((frac + '00').slice(0, 2));
}
