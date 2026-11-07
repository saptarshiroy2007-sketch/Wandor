# Code guide

**Audience:** a developer reading Wandor for the first time (the suggested reading order is in section 1). **Owner:** lead developer. Keep this in step with the code: when you add a module, add a row. Types, columns and endpoints are *not* repeated here; they are generated in [reference/](reference/). Module docstrings in the code are the detailed source for *why*; this page says *where things are*.

## 1. Reading order

1. `backend/app/main.py`: app assembly, CORS, startup.
2. `backend/app/models.py` then [reference/database.md](reference/database.md): the nouns.
3. `backend/app/database.py`, `plans.py`: settings and the plan catalogue.
4. `backend/app/auth.py`, `scoping.py`, `routers/auth.py`: who you are and what you may see.
5. One feature end to end: `routers/classes.py` + `schemas.py`.
6. The money: `services/subscriptions.py`, `services/access.py`, `services/fee_ledger.py`, `routers/payments.py`, `routers/billing.py`.
7. Frontend: `webapp/src/main.tsx`, `api/client.ts`, then one page per role.

## 2. Backend modules

### Core (`backend/app/`)

| File | Responsibility | Watch out for |
|---|---|---|
| `main.py` | Builds the FastAPI app, CORS (`CORS_ORIGINS`), routers, `/health`, scheduler start/stop, startup warnings (no commission set, local storage on a real database). `create_all()` only for SQLite. Uploads are **not** a static mount any more. | A `DataError` (bad id) becomes 404. |
| `database.py` | `Settings` (every env var; see [configuration](reference/configuration.md)), engine, `SessionLocal`, `get_db`. | Settings are read at import; tests set env **before** importing `app`. |
| `models.py` | All SQLAlchemy models and enums. | Docstrings here feed the generated database reference. |
| `schemas.py` | Pydantic request/response models and validators: `Phone` normalisation, `UtcIn`/`UtcOut` time handling, password rules. | The largest file; time and phone handling live here. |
| `auth.py` | Password hashing (bcrypt via passlib), JWT create/decode, the `get_current_*` dependencies, `get_current_freelance_teacher` (403 for institute teachers; used on every money endpoint), `get_billing_actor`, `get_inbox_actor` (any customer role; notifications). Every dependency checks the `role` claim and the account lock. | Parent tokens carry the **child's** id. |
| `scoping.py` | `owner_scope()` / `student_test_scope()` (the tenant filter) and `teacher_scope()` / `parent_request_scope()` / `assigned_batch_ids()` / `forbid_institute_teacher()` (the institute-teacher narrowing). | Never hand-write an `institute_id ==` filter in a router. A batch-less row is admin-only for an institute teacher. |
| `plans.py` | Plan catalogue: limits, features, base prices (rupees, GST added on top). | Prices are placeholders until set; Razorpay Plan amounts must be base + GST. |
| `ratelimit.py` | In-memory sliding-window limiter as a FastAPI dependency; client IP from `X-Forwarded-For` only when `RATE_LIMIT_TRUST_FORWARDED_FOR`. | Per process. |
| `timeutil.py` | `utcnow`, `fmt_local`, `month_start_utc` (Asia/Kolkata). | Falls back to a fixed +5:30 offset if tzdata is missing. |
| `batch_utils.py` | `normalize_batch()`: trims/collapses a typed batch name. | Tiny since batches became real entities. |

### Routers (`backend/app/routers/`): HTTP layer, one file per area

| File | Area |
|---|---|
| `auth.py` | Logins for every role (each counts wrong tries through `lockout`), OTP signup (teacher, institute), `signup-resend`, password change/reset, teacher profile (`/auth/me` includes `institute_name`), joining an institute. OTP cost caps live here (`_otp_may_be_sent`, `_send_otp`) |
| `classes.py` | Schedule / reschedule / cancel classes; student schedule. Sends the batch notices (`_notify_batch`: in-app rows, then WhatsApp/SMS) |
| `attendance.py` | Mark attendance (upsert, with `late`), per-class view, batch analytics, student summaries. Marking and analytics are blocked in grace |
| `tests.py` | Create MCQ / document tests, start / submit / flag attempts, grading, analytics, delete. Creating, starting and analytics are blocked in grace. Signs the document link on start |
| `students.py` | Teacher-side student CRUD (freelancers only for add/delete), passwords and parent PINs, CSV bulk import, student self profile and announcements |
| `batches.py` | Batch list / create / rename / delete for freelancers (rules shared with the institute admin through `services/batch_ops.py`) |
| `institute.py` | Institute admin: profile, teachers and their batch assignments, students, batches, **timetable and scheduling classes**, tests, **oversight** (`/institute/teachers/activity`, the parent inbox), announcements, overview, phone-alert status |
| `institute_fees.py` | Institute admin fees: reuses the `payments.py` handlers with an institute-wide actor, so the rules cannot drift |
| `payments.py` | Student/teacher **fee** flows (create fees, orders, verify, manual payment, receipts, payout status; freelance teachers only) **and the single Razorpay webhook** |
| `parents.py` | Parent view of a child: attendance (and monthly chart), fees, test results, classes, announcements, requests, progress-report PDF, pay fees |
| `communications.py` | Teacher announcements (with priority) and the teacher's parent-request inbox (reply, mark seen, resolve) |
| `messages.py` | Teacher to one parent, teacher to one student, student "contact me" inquiries, the phone-alert status |
| `notifications.py` | The in-app bell for all four customer roles: list, unread count, mark read |
| `billing.py` | **Wandor subscription**: plans, subscribe, verify, cancel, change plan, upgrade-now, invoices |
| `admin.py` | Founder panel: stats, account list, extend grace, ban, lift ban (audit-logged), the institute and freelancer **directories** with student counts, subscription, money blocks and the phone-alert switches |
| `uploads.py` | Upload test documents and profile photos; `GET /uploads/{name}` serves local files only for a valid signed link |

### Services (`backend/app/services/`): business rules; only these may change money, plan or access state

| File | Responsibility |
|---|---|
| `subscriptions.py` | The *Owner* concept, `effective_plan`, trials, limits (`assert_can_add_students/teacher`), Razorpay-to-local status mapping |
| `access.py` | Pure date maths: active / grace / banned; `assert_not_locked`, `assert_full_access` |
| `fee_ledger.py` | The only writer of fee paid state: `capture`, `record_manual`, `apply_refund`, `recompute` |
| `invoices.py` | GST maths, consecutive numbering per financial year, issuing invoices for real charges |
| `upgrades.py` | Prorated "upgrade now" through a one-off Order |
| `razorpay_client.py` | Thin Razorpay SDK wrapper (faked in tests) |
| `notify.py` | WhatsApp (templates) then SMS fallback |
| `fee_notices.py` | "New fee" and "payment received" notices (background tasks) |
| `fee_reminders.py` | Daily reminder job + the APScheduler wiring |
| `events.py` | **Who is told what by phone** (WhatsApp then SMS) for staff and parent events: cancellations, parent requests, replies, admin and important announcements, teacher messages. Honours the phone-alert switch. Runs as background tasks; never raises |
| `inapp.py` | **Who gets a bell row** for the same events and more (class changes, absences, test results, announcements, messages). Writes by recipient id, so it works with no phone number. Runs before the external sends; never raises |
| `lockout.py` | Per-phone wrong-guess counter with doubling locks (`auth_lockouts`), counted *before* the secret is checked |
| `storage.py` | `save_file` to local disk or S3; `signed_url()` makes the expiring link |
| `batch_ops.py` | Batch rename/delete rules shared by the freelancer and institute-admin routes |
| `report.py` | The parent progress-report PDF (reportlab) |
| `cleanup.py` | Delete a student / detach a teacher without orphaning their records or leaving notification rows |

### Scripts (`backend/scripts/`, run as `python -m scripts.<name>` from `backend/`)

| Script | Use |
|---|---|
| `create_platform_admin.py <phone> <password>` | Create a founder login or reset its password (also lifts a founder login lockout) |
| `set_payout_account.py` | Link a Razorpay Route account to an institute/teacher (operator-only on purpose: it controls where fee money goes) |
| `set_institute_password.py` | Set/reset an institute owner's password (its docstring predates institute self-signup; it is now mainly for resets) |
| `scripts/e2e/*` (repo root, not `backend/`) | Seed-and-check scripts that drive a real browser; see [testing.md](testing.md) |
| `gen_docs.py` | Regenerate `docs/reference/*` (`--check` to verify) |

### Migrations
`backend/alembic/versions/0001 ... 0025`. Conventions and the never-`stamp` rule: [database.md](database.md#3-migrations).

## 3. Frontend modules (`webapp/src/`)

| Path | Responsibility |
|---|---|
| `main.tsx` | Route table; every page except `Landing` and `RoleSelect` is a lazy chunk (`lazyWithRetry`: one automatic reload if a chunk is gone after a redeploy). Per-role guards (`Protected` = any teacher, `FreelancerProtected`, `StudentProtected`, `ParentProtected`, `InstituteProtected`, `BillingProtected`, `AdminProtected`), `HomeRoute` (landing for visitors, role home when signed in) |
| `api/client.ts` | The axios instance, every typed API function, the 403 locked-account interceptor, token + theme + teacher-mode helpers |
| `pages/` | One file per screen. Teacher: `Dashboard`, `ScheduleClass`, `ManageStudents`, `CreateTest`, `MarkAttendance`, `Payments`. Student: `StudentHome`, `TakeTest`. Parent: `ParentDashboard`. Institute admin: `InstituteDashboard`, `InstituteStudents`, `InstituteClasses` (week grid, schedule a class), `InstituteOversight` (teacher activity, parent inbox, announcements), fees (reuses `Payments`). Shared: `Billing`, `InvoicePage`, `Receipt`, `Settings`, `MyProfile`, `AccountLocked`, `ForgotPassword`. Public: `Landing`, `RoleSelect`, the login/signup pages. Founders: `AdminLogin`, `AdminDashboard` |
| `components/` | `Layout` (sidebar and phone tabs per role, notification bell), `NotificationBell`, `AccessBanner` (grace notice), `ThemeToggle`, `LoadingScreen`, `ListState` (`ErrorState` + `useLoadErrors`: the shared "could not load, retry" state), `ErrorBoundary`, `ResendCode`, `PasswordInput`, `PriorityPicker`, `ParentInbox`, `TeacherMessages`, `StudentDetail`, `BatchManager`, `InstituteOverview`, `PayableFees`, `SessionNotice`, and the per-dashboard stylesheets |
| `lib/` | `money.ts` (paise-exact rupee parsing and formatting), `errors.ts` (`errText`: always a string, even for a 422), `razorpay.ts` (loads Checkout), `teacherMode.ts` (freelance vs institute teacher, a UI hint only), `useNotifications.ts` (polling) |
| `plugins/lockTask.ts` | JS side of the native lock; a harmless no-op in a browser |
| `index.css` | App design system: tokens, buttons, forms, tables, nav, dark mode via `data-theme="dark"` |
| `landing.css` | Public landing and `/enter`, scoped under `.lp`, fixed palette (ignores dark mode on purpose) |

State is local React state plus `localStorage` (`wandor_token`, `wandor_role`, `wandor_theme`, `wandor_teacher_mode`) and a few `sessionStorage` flags (`wandor_can_pay`, `wandor_chunk_reload`). There is no global store. **Every rule is enforced by the API**; the UI only hides things (an institute teacher has no Fees tab, but the API would 403 anyway).

### Native (Android) code
Only the plugin **source** exists: `webapp/android-plugin-src/com/wandor/app/plugins/LockTaskPlugin.kt` (Kotlin). The Android project itself has **not been generated** (`webapp/android/` is git-ignored and absent). To build the app you run `npx cap add android`, copy the plugin in, register it in `MainActivity`, then build; see [deployment.md](deployment.md#6-android-app). Until then the lock is a no-op and the app is web-only.

## 4. Algorithms and rules worth knowing

| Where | What |
|---|---|
| `scoping.py::teacher_scope` | freelancer = `owner_scope`; institute teacher = `owner_scope` AND the row's batch is one they are assigned; a `Batch` uses its own id; a row with no batch is admin-only; zero assignments = nothing |
| `lockout.py::begin_attempt` | atomic `failures = failures + 1` *before* the secret is checked, so parallel guesses cannot all slip through; 5 tries per 15 minutes, then 15 min doubling to 24 h |
| `access.py::access_for_subscription` | `base = max(period end, enforcement start)`; grace starts at `base + 3d`; ban at `grace start + 15d` (or a later `grace_until`); an admin ban wins over everything |
| `invoices.py` | GST added on top, rounded half-up once on the GST amount; invoice built from what Razorpay actually charged |
| `upgrades.py::prorate_base` | `(new_base - old_base) x time_left / period_length` in integer paise, rounded half-up once, GST on top |
| `fee_ledger.recompute` | `net = sum(paid) - sum(refunded)`; paid when `net >= due`; net above due is flagged as overpaid |
| `tests.py` start/submit | One open attempt resumes; a submit later than `duration + TEST_SUBMIT_GRACE_SECONDS` is rejected; attempts capped by `TEST_MAX_ATTEMPTS` |

## 5. Dependencies

Backend pins are in `backend/requirements.txt` (dev/test adds `requirements-dev.txt`). Frontend in `webapp/package.json` (lockfile committed). Notable choices: `passlib[bcrypt]` + pinned `bcrypt==4.0.1` (newer bcrypt breaks passlib), `python-jose` for JWT, `psycopg[binary]` 3 for Postgres, `razorpay`, `twilio`, `boto3` (lazy), `apscheduler`, `reportlab` (the PDF report). Upgrade one at a time and run the full test suite. Fonts are self-hosted via `@fontsource*` so a wrapped app works offline.

## 6. Conventions

Comments explain *why*, not *what*; a module docstring states the rules the module protects. Routers stay thin; rules go in services. Errors are `HTTPException` with a plain-string `detail`. New env vars need an entry in `scripts/gen_docs.py` (it refuses to run otherwise).
