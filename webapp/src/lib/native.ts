import { Capacitor } from '@capacitor/core';
import { App } from '@capacitor/app';
import { StatusBar, Style } from '@capacitor/status-bar';

// Screens where Back should leave the app instead of walking history.
const ROOTS = new Set(['/', '/home', '/parent', '/institute', '/admin', '/enter', '/login']);

/** Native-shell behaviour. Does nothing in a normal browser tab. */
export function initNative(): void {
  if (!Capacitor.isNativePlatform()) return;

  StatusBar.setStyle({ style: Style.Dark }).catch(() => {});          // light icons on the ink bar
  StatusBar.setBackgroundColor({ color: '#111111' }).catch(() => {});
  StatusBar.setOverlaysWebView({ overlay: false }).catch(() => {});

  App.addListener('backButton', ({ canGoBack }) => {
    // A locked test must not be escapable with Back (TakeTest sets this flag while pinned).
    if (document.body.dataset.testLock === '1') return;
    if (canGoBack && !ROOTS.has(window.location.pathname)) window.history.back();
    else App.exitApp();
  });
}
