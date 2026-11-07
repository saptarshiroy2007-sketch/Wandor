import React, { Suspense, lazy } from 'react';
import LoadingScreen from './components/LoadingScreen';
import ReactDOM from 'react-dom/client';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import '@fontsource-variable/archivo/wdth.css';
import '@fontsource/ibm-plex-sans/400.css';
import '@fontsource/ibm-plex-sans/500.css';
import '@fontsource/ibm-plex-sans/600.css';
import '@fontsource/ibm-plex-mono/500.css';
import '@fontsource/ibm-plex-mono/600.css';
import '@fontsource/dm-sans/400.css';
import '@fontsource/dm-sans/500.css';
import '@fontsource/dm-sans/600.css';
import '@fontsource/dm-sans/700.css';
import '@fontsource/playfair-display/500.css';
import '@fontsource/playfair-display/600.css';
import '@fontsource/playfair-display/700.css';
import './index.css';
import RoleSelect from './pages/RoleSelect';
import Landing from './pages/Landing';
const Login = lazyWithRetry(() => import('./pages/Login'));
const TeacherSignup = lazyWithRetry(() => import('./pages/TeacherSignup'));
const InstituteSignup = lazyWithRetry(() => import('./pages/InstituteSignup'));
const StudentLogin = lazyWithRetry(() => import('./pages/StudentLogin'));
const ParentLogin = lazyWithRetry(() => import('./pages/ParentLogin'));
const ParentDashboard = lazyWithRetry(() => import('./pages/ParentDashboard'));
const InstituteLogin = lazyWithRetry(() => import('./pages/InstituteLogin'));
const ForgotPassword = lazyWithRetry(() => import('./pages/ForgotPassword'));
const InstituteDashboard = lazyWithRetry(() => import('./pages/InstituteDashboard'));
const InstituteStudents = lazyWithRetry(() => import('./pages/InstituteStudents'));
const InstituteClasses = lazyWithRetry(() => import('./pages/InstituteClasses'));
const InstituteOversight = lazyWithRetry(() => import('./pages/InstituteOversight'));
const Dashboard = lazyWithRetry(() => import('./pages/Dashboard'));
const ScheduleClass = lazyWithRetry(() => import('./pages/ScheduleClass'));
const TakeTest = lazyWithRetry(() => import('./pages/TakeTest'));
const Payments = lazyWithRetry(() => import('./pages/Payments'));
const ManageStudents = lazyWithRetry(() => import('./pages/ManageStudents'));
const CreateTest = lazyWithRetry(() => import('./pages/CreateTest'));
const MarkAttendance = lazyWithRetry(() => import('./pages/MarkAttendance'));
const StudentHome = lazyWithRetry(() => import('./pages/StudentHome'));
const Settings = lazyWithRetry(() => import('./pages/Settings'));
const MyProfile = lazyWithRetry(() => import('./pages/MyProfile'));
const Billing = lazyWithRetry(() => import('./pages/Billing'));
const Receipt = lazyWithRetry(() => import('./pages/Receipt'));
const InvoicePage = lazyWithRetry(() => import('./pages/InvoicePage'));
const AdminLogin = lazyWithRetry(() => import('./pages/AdminLogin'));
const AdminDashboard = lazyWithRetry(() => import('./pages/AdminDashboard'));
const AccountLocked = lazyWithRetry(() => import('./pages/AccountLocked'));
import ErrorBoundary from './components/ErrorBoundary';
import { getRole, getTeacherMode } from './api/client';

// Every page except the landing/role-select entry screens is its own chunk, so a phone on a slow
// connection downloads only the screen it opens. If a chunk fails to load (offline, or the site was
// redeployed and the old file is gone) reload ONCE to pick up the fresh build; a second failure falls
// through to the ErrorBoundary instead of looping.
function lazyWithRetry(factory: () => Promise<{ default: React.ComponentType }>) {
  return lazy(async () => {
    try {
      const mod = await factory();
      sessionStorage.removeItem('wandor_chunk_reload');
      return mod;
    } catch (err) {
      if (!sessionStorage.getItem('wandor_chunk_reload')) {
        sessionStorage.setItem('wandor_chunk_reload', '1');
        window.location.reload();
        return new Promise<{ default: React.ComponentType }>(() => {}); // page is reloading; never resolve
      }
      throw err;
    }
  });
}

function RouteLoading() {
  return <LoadingScreen messages={['Loading…', 'Getting things ready…']} />;
}

function isLoggedIn() {
  return !!localStorage.getItem('wandor_token');
}

function Protected({ children }: { children: React.ReactNode }) {
  if (!isLoggedIn() || getRole() !== 'teacher') return <Navigate to="/login" />;
  return <>{children}</>;
}

// Any logged-in role can reach /settings — each role sees appropriate content there.
function LoggedInOnly({ children }: { children: React.ReactNode }) {
  if (!isLoggedIn()) return <Navigate to="/" />;
  return <>{children}</>;
}

function StudentProtected({ children }: { children: React.ReactNode }) {
  return isLoggedIn() && getRole() === 'student' ? <>{children}</> : <Navigate to="/student-login" />;
}

function ParentProtected({ children }: { children: React.ReactNode }) {
  return isLoggedIn() && getRole() === 'parent' ? <>{children}</> : <Navigate to="/parent-login" />;
}

function InstituteProtected({ children }: { children: React.ReactNode }) {
  return isLoggedIn() && getRole() === 'institute_admin' ? <>{children}</> : <Navigate to="/institute-login" />;
}

// Billing is shared by exactly two roles: an independent teacher pays for themselves, an
// institute admin pays for the institute. A teacher who belongs to an institute never sees
// billing (roles plan) - the API returns 403 too, this just avoids a dead page.
function BillingProtected({ children }: { children: React.ReactNode }) {
  const role = getRole();
  if (role === 'teacher' && getTeacherMode().institute) return <Navigate to="/" />;
  return isLoggedIn() && (role === 'teacher' || role === 'institute_admin') ? <>{children}</> : <Navigate to="/" />;
}

// Fees are a freelancer-only area: an institute teacher is sent home (the API 403s as well).
function FreelancerProtected({ children }: { children: React.ReactNode }) {
  if (getTeacherMode().institute) return <Navigate to="/" />;
  return <Protected>{children}</Protected>;
}

function AdminProtected({ children }: { children: React.ReactNode }) {
  return isLoggedIn() && getRole() === 'platform_admin' ? <>{children}</> : <Navigate to="/admin-login" />;
}

function HomeRoute() {
  if (!isLoggedIn()) return <Landing />;
  const role = getRole();
  if (role === 'student') return <Navigate to="/home" />;
  if (role === 'parent') return <Navigate to="/parent" />;
  if (role === 'institute_admin') return <Navigate to="/institute" />;
  if (role === 'platform_admin') return <Navigate to="/admin" />;
  return <Dashboard />;
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
    <BrowserRouter>
      <Suspense fallback={<RouteLoading />}>
      <Routes>
        <Route path="/enter" element={<RoleSelect />} />
        <Route path="/login" element={<Login />} />
        <Route path="/teacher-signup" element={<TeacherSignup />} />
        <Route path="/institute-signup" element={<InstituteSignup />} />
        <Route path="/student-login" element={<StudentLogin />} />
        <Route path="/parent-login" element={<ParentLogin />} />
        <Route path="/admin-login" element={<AdminLogin />} />
        <Route path="/admin" element={<AdminProtected><AdminDashboard /></AdminProtected>} />
        <Route path="/account-locked" element={<AccountLocked />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/parent" element={<ParentProtected><ParentDashboard /></ParentProtected>} />
        <Route path="/institute-login" element={<InstituteLogin />} />
        <Route path="/institute" element={<InstituteProtected><InstituteDashboard /></InstituteProtected>} />
        <Route path="/institute/students" element={<InstituteProtected><InstituteStudents /></InstituteProtected>} />
        <Route path="/institute/classes" element={<InstituteProtected><InstituteClasses /></InstituteProtected>} />
        <Route path="/institute/fees" element={<InstituteProtected><Payments /></InstituteProtected>} />
        <Route path="/institute/oversight" element={<InstituteProtected><InstituteOversight /></InstituteProtected>} />
        <Route path="/home" element={<StudentProtected><StudentHome /></StudentProtected>} />
        <Route path="/settings" element={<LoggedInOnly><Settings /></LoggedInOnly>} />
        <Route path="/my-profile" element={<LoggedInOnly><MyProfile /></LoggedInOnly>} />
        <Route path="/receipt/:paymentId" element={<LoggedInOnly><Receipt /></LoggedInOnly>} />
        <Route path="/billing" element={<BillingProtected><Billing /></BillingProtected>} />
        <Route path="/billing/invoice/:invoiceId" element={<BillingProtected><InvoicePage /></BillingProtected>} />
        <Route path="/" element={<HomeRoute />} />
        <Route path="/schedule" element={<Protected><ScheduleClass /></Protected>} />
        <Route path="/students" element={<Protected><ManageStudents /></Protected>} />
        <Route path="/create-test" element={<Protected><CreateTest /></Protected>} />
        <Route path="/attendance" element={<Protected><MarkAttendance /></Protected>} />
        <Route path="/payments" element={<FreelancerProtected><Payments /></FreelancerProtected>} />
        <Route path="/test/:testId" element={<StudentProtected><TakeTest /></StudentProtected>} />
      </Routes>
      </Suspense>
    </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>
);


