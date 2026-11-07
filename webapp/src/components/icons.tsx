import type { ReactElement } from 'react';

// Line icons from the Wandor teacher-dashboard design. All inherit colour via currentColor.
const P: Record<string, ReactElement> = {
  home: <path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-6v-7h-4v7H4a1 1 0 0 1-1-1z" />,
  calendar: <><rect x="3" y="4" width="18" height="17" rx="2" /><path d="M16 2v4M8 2v4M3 10h18M8 14h3m-3 3h7" /></>,
  students: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20v-1.5A5 5 0 0 1 7.5 13h3a5 5 0 0 1 5 5V20M16 5.5a3.5 3.5 0 0 1 0 6.8M18 14a4 4 0 0 1 3.5 4v2" /></>,
  check: <><circle cx="12" cy="12" r="9" /><path d="m8 12 2.5 2.5L16.5 8" /></>,
  test: <><rect x="4" y="3" width="16" height="18" rx="2" /><path d="M8 8h8M8 12h8M8 16h5" /></>,
  testPlus: <><rect x="4" y="3" width="16" height="18" rx="2" /><path d="M8 8h8M8 12h5m-5 4h3m6-1v4m-2-2h4" /></>,
  chart: <><path d="M4 19V5m0 14h17" /><path d="m7 15 4-4 3 2 6-7" /></>,
  fees: <path d="M12 2v20M17 6.5c0-1.7-1.9-3-5-3S7 5 7 6.8 9 9.5 12 10s5 1.5 5 3.3-1.9 3.2-5 3.2-5-1.3-5-3" />,
  book: <><path d="M3 5.5A3.5 3.5 0 0 1 6.5 2H21v17H6.5A3.5 3.5 0 0 0 3 22z" /><path d="M3 5.5v13A3.5 3.5 0 0 1 6.5 15H21M8 6h8" /></>,
  userPlus: <><circle cx="9" cy="8" r="3" /><path d="M2 20v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2M17 8h5m-2.5-2.5v5" /></>,
  calPlus: <><rect x="3" y="4" width="18" height="17" rx="2" /><path d="M16 2v4M8 2v4M3 10h18M12 13v6m-3-3h6" /></>,
  building: <><path d="M4 21V5l8-3 8 3v16" /><path d="M9 21v-5h6v5M8 9h2m4 0h2M8 13h2m4 0h2" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1" /></>,
  gear: <><circle cx="12" cy="12" r="3" /><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M19 5l-2 2M7 17l-2 2" /></>,
  pin: <><path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21z" /><circle cx="12" cy="9.5" r="2.5" /></>,
  arrow: <path d="M5 12h14m-6-6 6 6-6 6" />,
  tick: <path d="m5 12 4 4L19 6" />,
  x: <path d="M6 6l12 12M18 6 6 18" />,
  mail: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="m3 7 9 6 9-6" /></>,
  bell: <><path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9z" /><path d="M10 20a2 2 0 0 0 4 0" /></>,
  download: <><path d="M12 3v12m-4.5-4.5L12 15l4.5-4.5" /><path d="M4 20h16" /></>,
};

export type IconName = keyof typeof P;

export function Icon({ name, size }: { name: IconName; size?: number }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {P[name]}
    </svg>
  );
}

/** Nav label -> icon. Unknown labels get a neutral one. */
export const NAV_ICON: Record<string, IconName> = {
  Classes: 'calendar', 'Class Schedule': 'calendar', Students: 'students', Tests: 'test', Attendance: 'check', Fees: 'fees',
  Home: 'home', Profile: 'user', Overview: 'home', Institute: 'building', Batches: 'book', Billing: 'fees', Teachers: 'user', Analytics: 'chart', 'Teacher activity': 'chart', 'Parent inbox': 'mail',
  Settings: 'gear', 'Academic Performance': 'chart', 'Tests & Results': 'test', Progress: 'chart', 'My Classes': 'calendar', 'Tests & Assignments': 'test', Results: 'chart', 'Fees & Payments': 'fees', More: 'gear', Announcements: 'bell', Contact: 'mail', 'Contact Teacher': 'mail',
};
