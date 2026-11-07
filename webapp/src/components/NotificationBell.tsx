import { useEffect } from 'react';
import LoadingScreen from './LoadingScreen';
import { useNavigate } from 'react-router-dom';
import { Icon } from './icons';
import type { NotificationsApi } from '../lib/useNotifications';
import { parseUtc } from '../lib/money';
import './notifications.css';

function ago(iso: string): string {
  const mins = Math.max(0, Math.round((Date.now() - parseUtc(iso).getTime()) / 60000));
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  const h = Math.round(mins / 60);
  if (h < 24) return `${h} h ago`;
  const d = Math.round(h / 24);
  return d === 1 ? 'yesterday' : `${d} days ago`;
}

const badge = (n: number) => (n > 99 ? '99+' : String(n));

/** The bell trigger. `variant="sidebar"` is a full-width row like the nav links; `"top"` is the
 *  compact icon button in the mobile top bar. Both toggle the one shared panel. */
export function BellButton({ nc, variant }: { nc: NotificationsApi; variant: 'sidebar' | 'top' }) {
  const label = nc.unread > 0 ? `Notifications, ${nc.unread} unread` : 'Notifications';
  return (
    <button type="button" className={variant === 'sidebar' ? 'sidebar-link bell-row' : 'nav-logout bell-top'}
      aria-label={label} aria-haspopup="dialog" aria-expanded={nc.open} onClick={nc.toggle}>
      <Icon name="bell" />
      {variant === 'sidebar' && <span className="bell-label">Notifications</span>}
      {nc.unread > 0 && <span className="bell-badge" aria-hidden="true">{badge(nc.unread)}</span>}
    </button>
  );
}

export function NotificationPanel({ nc }: { nc: NotificationsApi }) {
  const navigate = useNavigate();
  useEffect(() => {
    if (!nc.open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') nc.close(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [nc.open, nc.close]);
  if (!nc.open) return null;

  function go(id: string, link: string | null) {
    nc.markRead(id);
    if (link && link.startsWith('/')) { nc.close(); navigate(link); }
  }

  return (
    <>
      <div className="notif-backdrop" onClick={nc.close} aria-hidden="true" />
      <div className="notif-panel" role="dialog" aria-label="Notifications">
        <div className="notif-head">
          <strong>Notifications</strong>
          <span className="notif-head-actions">
            {nc.unread > 0 && <button type="button" className="notif-link" onClick={nc.markAll}>Mark all read</button>}
            <button type="button" className="notif-link" onClick={nc.close} aria-label="Close notifications"><Icon name="x" size={16} /></button>
          </span>
        </div>
        <div className="notif-list">
          {nc.loading && nc.items.length === 0 && <LoadingScreen inline messages={['Loading notifications…']} />}
          {nc.failed && <p className="notif-empty" role="alert">Couldn't load notifications. <button type="button" className="notif-link" onClick={nc.reload}>Try again</button></p>}
          {!nc.loading && !nc.failed && nc.items.length === 0 && (
            <p className="notif-empty">You're all caught up.<br /><span>Class changes, notices and replies will show up here.</span></p>
          )}
          {nc.items.map((n) => (
            <button type="button" key={n.id} className={`notif-item${n.is_read ? '' : ' unread'}`} onClick={() => go(n.id, n.link)}>
              <span className="notif-dot" aria-hidden="true" />
              <span className="notif-text">
                <span className="notif-title">{n.title}{!n.is_read && <span className="sr-only"> (unread)</span>}</span>
                {n.body && <span className="notif-body">{n.body}</span>}
                <span className="notif-time">{ago(n.created_at)}</span>
              </span>
            </button>
          ))}
        </div>
      </div>
    </>
  );
}
