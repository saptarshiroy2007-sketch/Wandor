import { useLayoutEffect } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { logout, getRole } from '../api/client';
import { useTeacherMode } from '../lib/teacherMode';
import { useNotifications } from '../lib/useNotifications';
import { BellButton, NotificationPanel } from './NotificationBell';
import AccessBanner from './AccessBanner';
import ThemeToggle from './ThemeToggle';
import { Icon, NAV_ICON } from './icons';
import './teacher-dash.css';

// ── Teacher: 5 destinations ──────────────────────────────────────────────────
const TEACHER_LINKS = [
  { to: '/',             label: 'Classes',    end: true  },
  { to: '/students',     label: 'Students',   end: false },
  { to: '/create-test',  label: 'Tests',      end: false },
  { to: '/attendance',   label: 'Attendance', end: false },
  { to: '/payments',     label: 'Fees',       end: false },
];

// ── Institute admin: Teachers and Batches are #hash anchors on the /institute page (scrolled to by
// InstituteDashboard); Students and Billing are their own routes. Analytics etc. are left out until they exist.
// Student: the section entries are anchors on the home page (hash), scrolled to by StudentHome.
const STUDENT_LINKS = [
  { to: '/home', label: 'Home', end: true, disabled: false },
  { to: '/home', hash: '#classes', label: 'My Classes', end: false, disabled: false },
  { to: '/home', hash: '#tests', label: 'Tests & Assignments', end: false, disabled: false },
  { to: '/home', hash: '#results', label: 'Results', end: false, disabled: false },
  { to: '/home', hash: '#announcements', label: 'Announcements', end: false, disabled: false },
  { to: '/home', hash: '#fees', label: 'Fees & Payments', end: false, disabled: false },
  { to: '/home', hash: '#contact', label: 'Contact Teacher', end: false, disabled: false },
  { to: '/my-profile', label: 'Profile', end: false, disabled: false },
];
const STUDENT_BOTTOM = [
  { to: '/home', label: 'Home', end: true, disabled: false },
  { to: '/home', hash: '#classes', label: 'Classes', end: false, disabled: false },
  { to: '/home', hash: '#results', label: 'Results', end: false, disabled: false },
  { to: '/settings', label: 'More', end: false, disabled: false },
];
// Parent: section entries are anchors on the overview page (hash), scrolled to by ParentDashboard.
const PARENT_LINKS = [
  { to: '/parent', label: 'Overview', end: true, disabled: false },
  { to: '/parent', hash: '#classes', label: 'Class Schedule', end: false, disabled: false },
  { to: '/parent', hash: '#attendance', label: 'Attendance', end: false, disabled: false },
  { to: '/parent', hash: '#performance', label: 'Academic Performance', end: false, disabled: false },
  { to: '/parent', hash: '#tests', label: 'Tests & Results', end: false, disabled: false },
  { to: '/parent', hash: '#fees', label: 'Fees & Payments', end: false, disabled: false },
  { to: '/parent', hash: '#announcements', label: 'Announcements', end: false, disabled: false },
  { to: '/parent', hash: '#contact', label: 'Contact Teacher', end: false, disabled: false },
];
const PARENT_BOTTOM = [
  { to: '/parent', label: 'Overview', end: true, disabled: false },
  { to: '/parent', hash: '#performance', label: 'Progress', end: false, disabled: false },
  { to: '/parent', hash: '#fees', label: 'Fees', end: false, disabled: false },
  { to: '/parent', hash: '#contact', label: 'Contact', end: false, disabled: false },
  { to: '/settings', label: 'More', end: false, disabled: false },
];

const INSTITUTE_LINKS = [
  { to: '/institute', label: 'Overview', end: true, disabled: false },
  { to: '/institute/students', label: 'Students', end: false, disabled: false },
  { to: '/institute/fees', label: 'Fees', end: false, disabled: false },
  { to: '/institute/classes', hash: '#timetable', label: 'Classes', end: false, disabled: false },
  { to: '/institute/classes', hash: '#tests', label: 'Tests', end: false, disabled: false },
  { to: '/institute', hash: '#teachers', label: 'Teachers', end: false, disabled: false },
  { to: '/institute', hash: '#batches', label: 'Batches', end: false, disabled: false },
  { to: '/institute/oversight', hash: '#activity', label: 'Teacher activity', end: false, disabled: false },
  { to: '/institute/oversight', hash: '#inbox', label: 'Parent inbox', end: false, disabled: false },
  { to: '/institute/oversight', hash: '#announce', label: 'Announcements', end: false, disabled: false },
  { to: '/billing', label: 'Billing', end: false, disabled: false },
];

type NavItem =
  | { to: string; label: string; end: boolean; disabled: false; hash?: string }
  | { to: null;   label: string;               disabled: true  };

function getLinks(role: string | null, instituteTeacher = false): NavItem[] {
  // Institute teachers never see money: no Fees. (Billing was never in the teacher nav.)
  if (role === 'teacher')       return (instituteTeacher ? TEACHER_LINKS.filter((l) => l.to !== '/payments') : TEACHER_LINKS) as NavItem[];
  if (role === 'student')       return STUDENT_LINKS as NavItem[];
  if (role === 'parent')        return PARENT_LINKS as NavItem[];
  if (role === 'institute_admin') return INSTITUTE_LINKS as NavItem[];
  return [];
}

export default function Layout({ children }: { children: React.ReactNode }) {
  const role = getRole();
  const mode = useTeacherMode();
  const instituteTeacher = role === 'teacher' && mode.institute;
  const links = getLinks(role, instituteTeacher);
  const bottomLinks = role === 'student' ? (STUDENT_BOTTOM as NavItem[]) : role === 'parent' ? (PARENT_BOTTOM as NavItem[]) : links;
  const loc = useLocation();
  const nc = useNotifications();

  // One renderer for sidebar + bottom tabs. Student entries can carry a #hash, which NavLink ignores
  // when deciding "active", so those are matched on pathname + hash by hand.
  function item(l: NavItem, base: 'sidebar-link' | 'bottom-tab', withIcon: boolean) {
    if (l.disabled) return null;
    const content = <>{withIcon && <Icon name={NAV_ICON[l.label] ?? 'home'} />}{l.label}</>;
    if (role === 'student' || role === 'parent' || role === 'institute_admin') {
      const active = loc.pathname === l.to && (loc.hash || '') === (l.hash || '');
      return <Link key={l.label} to={{ pathname: l.to, hash: l.hash || '' }} className={active ? `${base} active` : base}>{content}</Link>;
    }
    return (
      <NavLink key={l.label} to={l.to} end={l.end} className={({ isActive }) => isActive ? `${base} active` : base}>{content}</NavLink>
    );
  }

  // Dashboard styles are scoped to body.dash so pre-login pages (landing, role select, login, signup) keep their own look.
  useLayoutEffect(() => {
    document.body.classList.add('dash');
    return () => document.body.classList.remove('dash');
  }, []);

  function handleLogout() {
    logout();
    window.location.href = '/';
  }

  return (
    <div className="app-shell">
      <aside className="desktop-sidebar">
        <span className="brand"><span className="brand-mark">W</span><span className="brand-word">Wandor</span></span>
        <BellButton nc={nc} variant="sidebar" />
        <div className="sidebar-caption">{instituteTeacher && mode.instituteName ? mode.instituteName.toUpperCase() : 'WORKSPACE'}</div>
        <div className="sidebar-links">
          {links.map((l) => l.disabled ? (
            <span key={l.label} className="sidebar-link disabled">{l.label}</span>
          ) : item(l, 'sidebar-link', true))}
        </div>
        <div className="sidebar-bottom">
          <ThemeToggle />
          <NavLink to="/settings" className="sidebar-link"><Icon name="gear" />Settings</NavLink>
          <button className="sidebar-logout" onClick={handleLogout}>Log out</button>
          <span className="sidebar-tagline">{role === 'student' ? <>Learn.<br />Achieve.<br />Grow.</> : role === 'parent' ? <>Together.<br />For their<br />bright future.</> : role === 'institute_admin' ? <>Manage.<br />Teach.<br />Grow.</> : <>Teach.<br />Inspire.<br />Grow.</>}</span>
        </div>
      </aside>
      <nav className="nav mobile-topbar">
        <div className="nav-inner">
          <span className="brand"><span className="brand-mark">W</span><span className="brand-word">Wandor</span></span>
          <span className="mobile-spacer" />
          <BellButton nc={nc} variant="top" />
          <ThemeToggle />
          <NavLink to="/settings" className="nav-logout" title="Settings" aria-label="Settings" style={{ textDecoration: 'none' }}>⚙</NavLink>
          <button className="nav-logout" onClick={handleLogout}>Log out</button>
        </div>
      </nav>
      <main className="app-main">
        <div className="page">
          <AccessBanner />
          {children}
        </div>
      </main>
      <NotificationPanel nc={nc} />
      {bottomLinks.length > 0 && (
        <div className="bottom-tab-bar"><div className="bottom-tab-bar-inner">
          {bottomLinks.map((l) => l.disabled ? (
            <span key={l.label} className="bottom-tab disabled" title="Coming soon">{l.label}</span>
          ) : item(l, 'bottom-tab', true))}
        </div></div>
      )}
    </div>
  );
}
