import { Capacitor } from '@capacitor/core';
import { PushNotifications } from '@capacitor/push-notifications';
import { api, BASE_URL, getRole, setLogoutHook } from '../api/client';

/**
 * Push notifications (Android, via Firebase Cloud Messaging). Native app only; a no-op in a browser.
 *
 * Off unless VITE_PUSH_ENABLED=true. That flag is set in .env.android once google-services.json is in
 * android/app: calling register() on a build WITHOUT that file can crash the app, so a build with no
 * Firebase config must never reach it.
 */
const TOKEN_KEY = 'wandor_push_token';
let listenersAdded = false;
let handledAuth: string | null = null; // the login token we already registered for

function enabled() {
  return Capacitor.isNativePlatform() && import.meta.env.VITE_PUSH_ENABLED === 'true';
}

async function sendToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
  try {
    await api.post('/devices/register', { token, platform: 'android' });
  } catch {
    handledAuth = null; // try again on the next navigation
  }
}

/** Safe to call often (every navigation): it only acts when the signed-in session changes. */
export async function setupPush(): Promise<void> {
  if (!enabled()) return;
  const auth = localStorage.getItem('wandor_token');
  const role = getRole();
  if (!auth || !role || role === 'platform_admin' || auth === handledAuth) return;
  handledAuth = auth;
  try {
    let perm = await PushNotifications.checkPermissions();
    if (perm.receive === 'prompt' || perm.receive === 'prompt-with-rationale') {
      perm = await PushNotifications.requestPermissions();
    }
    if (perm.receive !== 'granted') return;

    if (!listenersAdded) {
      listenersAdded = true;
      await PushNotifications.addListener('registration', (t) => sendToken(t.value));
      await PushNotifications.addListener('registrationError', (e) => console.warn('Push registration failed', e));
    }
    await PushNotifications.createChannel({
      id: 'wandor_default', name: 'Class and fee updates', description: 'Cancellations, reschedules, fees',
      importance: 4, visibility: 1,
    });
    await PushNotifications.register();
  } catch (e) {
    handledAuth = null;
    console.warn('Push setup failed', e);
  }
}

// On logout, take this phone off the account so the next person on it is not pushed the last one's notices.
// keepalive lets the request finish even though logout navigates away immediately.
setLogoutHook((authToken) => {
  handledAuth = null;
  const token = localStorage.getItem(TOKEN_KEY);
  if (!enabled() || !token || !authToken) return;
  localStorage.removeItem(TOKEN_KEY);
  fetch(`${BASE_URL}/devices/unregister`, {
    method: 'POST',
    keepalive: true,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${authToken}` },
    body: JSON.stringify({ token, platform: 'android' }),
  }).catch(() => {});
});
