// Razorpay Checkout loader + promise wrapper. Checkout is a hosted script (it can't be
// bundled), so it's injected on first use rather than slowing every page load.

/** The slice of Razorpay's Checkout object this app uses. */
interface RazorpayCheckout {
  open(): void;
  on(event: 'payment.failed', handler: (res: { error?: { description?: string } }) => void): void;
}

declare global {
  interface Window { Razorpay?: new (options: Record<string, unknown>) => RazorpayCheckout; }
}

let loader: Promise<void> | null = null;

function loadCheckoutScript(): Promise<void> {
  if (window.Razorpay) return Promise.resolve();
  if (!loader) {
    loader = new Promise<void>((resolve, reject) => {
      const el = document.createElement('script');
      el.src = 'https://checkout.razorpay.com/v1/checkout.js';
      el.onload = () => resolve();
      el.onerror = () => { loader = null; reject(new Error('Could not load the payment window. Check your connection.')); };
      document.body.appendChild(el);
    });
  }
  return loader;
}

export class CheckoutDismissed extends Error {
  constructor() { super('Payment cancelled'); }
}

/** Opens Razorpay Checkout. Resolves with Razorpay's success payload (payment id + signature
 *  etc.). A failed attempt does NOT settle the promise: Checkout lets the customer retry in the
 *  same window, and a retry that succeeds must still resolve (rejecting on the first failure
 *  would make that later success invisible, so the caller would never verify it). The promise
 *  rejects only when the window is closed: with CheckoutDismissed if nothing failed, or with
 *  an Error carrying Razorpay's last failure description if the last attempt failed. */
export async function openCheckout(options: Record<string, unknown>): Promise<Record<string, string>> {
  await loadCheckoutScript();
  const Razorpay = window.Razorpay;
  if (!Razorpay) throw new Error('Could not load the payment window. Check your connection.');
  return new Promise((resolve, reject) => {
    let lastFailure: string | null = null;
    const rzp = new Razorpay({
      theme: { color: '#c1272d' },
      ...options,
      handler: (res: Record<string, string>) => resolve(res),
      modal: {
        ondismiss: () => reject(lastFailure ? new Error(lastFailure) : new CheckoutDismissed()),
      },
    });
    rzp.on('payment.failed', (res) => {
      lastFailure = res?.error?.description || 'Payment failed';
    });
    rzp.open();
  });
}
