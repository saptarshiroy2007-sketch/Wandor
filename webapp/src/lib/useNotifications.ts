import { useCallback, useEffect, useRef, useState } from 'react';
import {
  getUnreadCount, listNotifications, markAllNotificationsRead, markNotificationRead, type NotificationItem,
} from '../api/client';

const POLL_MS = 60_000;

/** State for the notification bell. Polls the cheap unread-count call once a minute while the tab is
 *  visible (and again when it regains focus); loads the full list only when the panel is opened.
 *  Failures are swallowed on purpose: a flaky network must never break the page, the bell just
 *  keeps showing what it last knew. */
export function useNotifications() {
  const [unread, setUnread] = useState(0);
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const openRef = useRef(open);
  openRef.current = open;
  const itemsRef = useRef(items);  // latest list, readable synchronously (state updaters run later)
  itemsRef.current = items;

  const loadList = useCallback(async () => {
    setLoading(true);
    try {
      const r = await listNotifications(30);
      setItems(r.items); setUnread(r.unread_count); setFailed(false);
    } catch { setFailed(true); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => {
    let alive = true;
    const tick = () => {
      if (document.visibilityState === 'hidden') return;
      if (openRef.current) { loadList(); return; }
      getUnreadCount().then((n) => { if (alive) setUnread(n); }).catch(() => {});
    };
    tick();
    const t = setInterval(tick, POLL_MS);
    document.addEventListener('visibilitychange', tick);
    window.addEventListener('focus', tick);
    return () => { alive = false; clearInterval(t); document.removeEventListener('visibilitychange', tick); window.removeEventListener('focus', tick); };
  }, [loadList]);

  const toggle = useCallback(() => {
    setOpen((o) => { if (!o) loadList(); return !o; });
  }, [loadList]);
  const close = useCallback(() => setOpen(false), []);

  /** Optimistic: the row flips to read immediately; the server call follows. Whether it WAS unread is
   *  decided from the ref, not from inside a state updater (React runs those later, so a flag set
   *  there is not yet true when the badge is adjusted), and the ref is updated at once so a quick
   *  double-click can't count the same notification twice. */
  const markRead = useCallback((id: string) => {
    const target = itemsRef.current.find((x) => x.id === id);
    if (target && !target.is_read) {
      itemsRef.current = itemsRef.current.map((x) => (x.id === id ? { ...x, is_read: true } : x));
      setItems(itemsRef.current);
      setUnread((n) => Math.max(0, n - 1));
    }
    markNotificationRead(id).catch(() => {});
  }, []);

  const markAll = useCallback(() => {
    setItems((xs) => xs.map((x) => ({ ...x, is_read: true })));
    setUnread(0);
    markAllNotificationsRead().catch(() => {});
  }, []);

  return { unread, items, open, loading, failed, toggle, close, markRead, markAll, reload: loadList };
}

export type NotificationsApi = ReturnType<typeof useNotifications>;
