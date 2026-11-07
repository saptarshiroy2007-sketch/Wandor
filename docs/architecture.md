# Architecture

**Audience:** anyone changing Wandor or deciding how to extend it. **Owner:** the lead developer. Update this when a component, integration or data flow changes; record *why* in an [ADR](adr/README.md).

## 1. What Wandor is

A multi-tenant app for Indian coaching centres and independent teachers: schedule classes, take attendance, run tests (including locked document tests once the Android app exists), message parents and students, and collect student fees. Teachers and institutes pay Wandor a subscription. The two co-founders operate the business from a separate platform-admin panel.

## 2. System context

```mermaid
flowchart LR
    T[Teacher]:::p --> APP
    I[Institute owner]:::p --> APP
    S[Student]:::p --> APP
    P[Parent]:::p --> APP
    F[Founders]:::p --> APP

    APP["Wandor<br/>(web app + API; Android wrapper planned)"]

    APP --> DB[("Supabase Postgres")]
    APP --> RZP["Razorpay<br/>subscriptions, fee payments, Route payouts"]
    APP --> WA["WhatsApp Cloud API (Meta)"]
    APP --> SMS["Twilio SMS (fallback)"]
    APP --> OBJ[("S3-compatible private bucket<br/>test papers, photos")]
    RZP -- "webhook (signed)" --> APP

    classDef p fill:#F2EFE6,stroke:#111,color:#111;
```

Five logins exist, matching five token roles (see [security.md](security.md)): `teacher`, `student`, `parent`, `institute_admin` and `platform_admin` (the founders; **Super admin** in the UI). The product names four *people* ([ADR-0014](adr/0014-roles-and-institute-teacher-scope.md)):

| Person | Login | Scope |
|---|---|---|
| Super admin | `platform_admin` | Every account, read-mostly, plus ban / grace / phone-alert switches |
| Institute admin | `institute_admin` | One institute: students, teachers, batches, fees, billing, oversight |
| Institute teacher | `teacher` (with an institute) | Only the batches assigned to them; **no money**, no structure changes |
| Freelance teacher | `teacher` (no institute) | Their own students and everything about them, fully separate from institutes |

Students and parents are created by their teacher or institute; they never self-register.

## 3. Containers

```mermaid
flowchart TB
    subgraph Client
      W["React web app<br/>Vite, react-router, axios"]
      A["Android app (planned)<br/>Capacitor wrapper around the same React build<br/>+ LockTask plugin source (Kotlin)"]
    end
    subgraph Backend["FastAPI backend (one process)"]
      R["Routers<br/>auth, classes, attendance, tests, students, batches, payments, billing,<br/>parents, institute, institute_fees, communications, messages,<br/>notifications, admin, uploads"]
      SV["Services<br/>subscriptions, access, fee_ledger, invoices, upgrades, lockout,<br/>events, inapp, notify, fee_notices, fee_reminders, storage, cleanup"]
      M["SQLAlchemy models + Alembic migrations"]
      J["APScheduler<br/>daily fee reminder job (in-process)"]
    end
    W -- "HTTPS + Bearer JWT" --> R
    A -- "HTTPS + Bearer JWT" --> R
    R --> SV --> M --> DB[("Postgres")]
    J --> SV
```

| Container | Tech | Where it lives |
|---|---|---|
| Web app | React 18, Vite, TypeScript | `webapp/` (static site; `vercel.json` rewrites everything to `index.html`) |
| Android app | Capacitor 6 around the same build | **Not generated yet.** `capacitor.config.ts` and the lock plugin source exist; `webapp/android/` does not ([deployment.md](deployment.md#6-android-app)) |
| API | FastAPI, SQLAlchemy 2, Pydantic v2 | `backend/app/` |
| Database | Postgres 16 (Supabase) in production, SQLite for disposable local dev | `backend/alembic/` owns the schema |
| Scheduler | APScheduler `BackgroundScheduler`, inside the API process | `backend/app/services/fee_reminders.py` |

**One codebase for web and mobile** is deliberate ([ADR-0001](adr/0001-capacitor-over-native.md)). The only native code planned is the screen-lock plugin.

## 4. Backend layering

```
HTTP request
  -> router (app/routers/*.py)        validates input (schemas.py), picks the auth dependency
  -> auth dependency (app/auth.py)    decodes the JWT, loads the user, checks the account is not locked
  -> service (app/services/*.py)      business rules; the only code allowed to change money/plan/access state
  -> models (app/models.py)           SQLAlchemy; Alembic keeps the real schema in line
```

Rules that keep it coherent (each is enforced in one place; see the linked module):

| Rule | Where |
|---|---|
| Every tenant-scoped query uses the same filter, so data can't leak across institutes or independent teachers; an institute teacher is narrowed again to their assigned batches | `app/scoping.py` (`owner_scope`, `student_test_scope`, `teacher_scope`), [ADR-0003](adr/0003-tenant-scoping.md), [ADR-0014](adr/0014-roles-and-institute-teacher-scope.md) |
| What plan an account may use is decided in exactly one function | `services/subscriptions.py::effective_plan` |
| Whether an account is active, in grace or banned is pure date maths over one subscription row | `services/access.py`, [ADR-0005](adr/0005-derived-access-lifecycle.md) |
| A fee's paid/unpaid state changes only through the ledger; the `amount_paid`/`is_paid` columns are a cache | `services/fee_ledger.py`, [ADR-0006](adr/0006-fee-payment-ledger.md) |
| Money is integer paise everywhere; GST is added on top of the base price | `services/invoices.py`, `plans.py` |
| Stored times are naive UTC, sent to clients with a trailing `Z` | `schemas.py` (`UtcIn`/`UtcOut`), `timeutil.py`, [ADR-0002](adr/0002-utc-timestamps.md) |
| Notifications never run in the request path and never raise. Who gets a bell row is decided in `inapp.py`, who gets a phone message in `events.py` | `services/inapp.py`, `services/events.py`, `services/fee_notices.py`, `routers/classes.py::_notify_batch` |
| Guessable secrets (PINs, passwords, OTPs) are protected by per-phone counters kept in the database, counted before the check | `services/lockout.py`, `routers/auth.py::_otp_may_be_sent`, [ADR-0016](adr/0016-per-phone-lockout.md) |
| Uploaded files are never public; the API signs an expiring link on the way out | `services/storage.py::signed_url`, [ADR-0015](adr/0015-private-uploads-signed-links.md) |

## 5. Key flows

### 5.1 Login and authorization

```mermaid
sequenceDiagram
    participant U as User (any role)
    participant API as FastAPI
    participant DB as Postgres
    U->>API: POST /auth/login (or student-login, parent-login, institute-login, admin/login)
    API->>DB: count this try against the phone (lockout), then find account, verify bcrypt hash
    API-->>U: JWT {sub: id, role, exp 24h}
    U->>API: any request with Authorization: Bearer JWT
    API->>API: get_current_<role>: decode, require role claim == expected
    API->>DB: load user, compute account access (active / grace / banned)
    alt banned
        API-->>U: 403 + X-Account-Status header
    else ok
        API-->>U: response
    end
```

The `role` claim means one token type can never act as another role. Five wrong tries for one phone within 15 minutes lock that phone (429), whatever the account. Students and parents share an id space: a **parent token's `sub` is the child's student id**.

### 5.2 Student fee payment (money goes to the teacher/institute, not Wandor)

```mermaid
sequenceDiagram
    participant S as Student or parent
    participant API
    participant RZP as Razorpay
    participant L as fee_ledger
    S->>API: POST /payments/create-order (fee id, amount)
    API->>RZP: create Order with a Route transfer to the owner's linked account
    API-->>S: order id + key
    S->>RZP: pays in Razorpay Checkout (browser/app)
    S->>API: POST /payments/verify (HMAC signature)
    API->>L: capture(payment)   (idempotent)
    RZP->>API: POST /payments/webhook  payment.captured  (signed)
    API->>L: capture(payment)   (same payment: no double count)
    API-->>S: receipt, notices sent in background
```

Both the browser call and the webhook land in `fee_ledger.capture()` in either order; whichever arrives second is a no-op. Without a linked Razorpay account, online payment is unavailable and the teacher records cash/UPI manually.

### 5.3 Wandor subscription (what teachers/institutes pay us)

`POST /billing/subscribe` creates a Razorpay Subscription; Checkout runs in the browser; `POST /billing/verify` checks the signature for instant UI update; **the webhook is the source of truth** for renewals, failures and cancellations. Each charge issues a GST invoice (`services/invoices.py`, numbers like `WND/2627/000001`, consecutive per financial year). "Upgrade now" charges the prorated difference through a one-off Razorpay Order, not the Subscription-update API, because that API refuses UPI mandates (`services/upgrades.py`).

### 5.4 Account access lifecycle

```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> Buffer: paid period ends unpaid
    Buffer --> Grace: after BILLING_GRACE_DAYS (3)
    Grace --> Banned: after LIMITED_GRACE_DAYS (15)
    Buffer --> Active: payment
    Grace --> Active: payment
    Banned --> Active: payment (if not admin-banned)
    Active --> Banned: founder bans
    Banned --> Active: founder lifts ban
    note right of Buffer: still active to the app, full features
    note right of Grace: attendance, tests, analytics are off
```

Never stored: it is computed from the subscription row on every request, so paying fixes it instantly with no job to run. Off entirely until `ENFORCEMENT_START` is set. Details and edge cases: [business-rules.md](business-rules.md).

### 5.5 Notifications and messaging

One event (a class cancelled, an announcement, a parent message) can produce two kinds of delivery, both sent from background tasks after the response:

| Channel | Who decides | When | Cost |
|---|---|---|---|
| **In-app bell** (`notifications` table) | `services/inapp.py` | Always, by recipient id, so it works with no phone number and when WhatsApp fails. Student and parent inboxes are separate | Free |
| **WhatsApp then SMS** | `services/events.py`, `fee_notices.py`, `fee_reminders.py` | Class notices to students and parents; fee notices; staff alerts. **Important announcements and teacher messages reach phones only when the account's phone-alert switch is on** (default off, flipped only by a founder) | **Paid per message**; no quota or billing for extras exists yet |

```mermaid
flowchart LR
    E["Event<br/>(cancel, announcement, message)"] --> I["inapp.py<br/>bell rows"]
    E --> V["events.py"]
    V --> G{"phone alerts<br/>switch on?"}
    G -- yes --> N["notify.py<br/>WhatsApp, SMS fallback"]
    G -- no --> X["nothing sent to phones"]
```

Messaging rules agreed with the owner: a teacher can message **one parent** (phone only if that parent has no login *and* the switch is on) or **one student** (in-app only, never phone); a student can send a "please contact me" **inquiry** to their batch's teachers (in-app only, rate limited); parents message their teacher or request a meeting, and the institute admin sees every request. There is **no push**: the bell polls a cheap unread-count every 60 seconds while the tab is visible. Phone numbers are stored as bare digits and `DEFAULT_COUNTRY_CODE` is added only when sending.

### 5.6 Locked tests (Android, not built yet)

`TakeTest` calls the native `LockTask.startLock` (Android screen pinning). If the student leaves (Home, app switch, notification shade), the plugin emits `leaveAttempt` and the page POSTs a flag to the attempt. It **flags** cheating, it does not prevent it ([ADR-0008](adr/0008-screen-pinning-lock.md)). In a browser tab the lock is a no-op, which is the only mode that exists today because the Android project has not been generated. The paper itself is a signed link that expires after an hour; `TakeTest` renews it before it lapses by calling `start` again, which resumes the same attempt.

### 5.7 Who sees what (institute teacher scoping)

```mermaid
flowchart TB
    T["teacher token"] --> Q{"institute_id set?"}
    Q -- no --> F["Freelance teacher<br/>owner_scope: everything of their own,<br/>including fees and billing"]
    Q -- yes --> A["assigned_batch_ids(teacher)"]
    A --> S["teacher_scope: rows whose batch<br/>is in that list. None assigned = nothing"]
    S --> M["Money, billing, add/delete student,<br/>batch create/rename/delete: 403"]
```

The institute admin, not the teacher, owns structure and money. Rows with no batch are admin-only for an institute teacher.

## 6. Frontend structure

```
webapp/src/
  main.tsx            routes (lazy chunks), role guards (Protected / FreelancerProtected / StudentProtected / ...)
  api/client.ts       axios instance, every API call, token + theme + teacher-mode helpers, locked-account interceptor
  pages/              one file per screen (Landing, RoleSelect, per-role dashboards, billing, admin...)
  components/         Layout (sidebar + phone tabs + bell), NotificationBell, ListState (retry state), LoadingScreen,
                      AccessBanner, ThemeToggle, PayableFees, messaging and inbox components...
  lib/                money.ts, errors.ts, razorpay.ts (Checkout loader), teacherMode.ts, useNotifications.ts
  plugins/lockTask.ts the JS side of the native lock plugin (no-op on web)
  index.css           app design tokens and components;  landing.css  the public landing + /enter
```

Routing is client-side (`react-router`). A guard per role redirects to that role's login. Role -> home: teacher `/`, student `/home`, parent `/parent`, institute admin `/institute`, founder `/admin`. A teacher's navigation depends on `GET /auth/me`'s `institute_name` (cached as `wandor_teacher_mode`): an institute teacher loses Fees, Billing and the add/delete controls. That is a hint for the user; the API enforces it.

## 7. Deployment view

See [deployment.md](deployment.md). In short: static web build on a static host, API on one container/process, Supabase Postgres, a **private** S3-compatible bucket (required in production, because local disk is lost on redeploy), and later an Android app built in Android Studio.

## 8. Known architectural limits

| Limit | Consequence | When to fix |
|---|---|---|
| Rate limiter and scheduler are **in-process** | With 2+ API instances the effective limit multiplies and the fee-reminder job runs once per instance (duplicate reminders) | Before running more than one instance: move counters to Redis; run the job on exactly one instance (`FEE_REMINDER_ENABLED=false` on the rest) |
| Local-disk uploads | Lost on redeploy; not shared across instances | Use `STORAGE_BACKEND=s3` with a private bucket in production (the API warns at startup otherwise) |
| Admin account list/stats load all subscriptions in Python (the newer directories use SQL `COUNT`/`SUM`) | Slow past a few thousand accounts | Move the account list and stats to SQL aggregation |
| `CORS_ORIGINS` defaults to `*` | Any website can call the API from a browser (it still needs a valid token, sent in a header, not a cookie) | Set the real origins before launch |
| Notification rows are never pruned and the bell polls | The table grows (about two rows per student per class change); new items appear within a minute | Nightly delete of rows older than ~90 days; push if latency matters |
| Phone messages have no quota or billing | With the switch on, an account sends unlimited paid messages | Build quota and extras billing, or leave the switch off by default (it is) |
| Screen-pinning lock is flag-only and not yet built into an Android app | A determined student can exit; it is logged. Until the app exists, locked tests have no lock at all | Generate the Android project; device-owner/MDM tier if a customer needs it |
| Login token in `localStorage` for 24 h, no refresh or revocation | Any future script-injection bug leaks sessions | Owner decision; httpOnly cookies need CORS and CSRF work |
