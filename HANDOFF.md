# Wandor — HANDOFF

> **START HERE (latest: 2026-11-07, audit items 7-9).** Read the LAST section, "Audit items 7, 8, 9: student/teacher messages, admin week grid + schedule a class, teacher notices by phone (2026-11-07)". It also lists exactly what is still open (items 10-12 need a real phone or an owner decision).

> **START HERE (latest: 2026-11-06).** The **gap audit is COMPLETE**: C11 (super admin sees subscriptions, invoices and student fees) was the last item. Read the LAST section, "Follow-up session: gap audit C11 (super admin money view), 2026-11-06". What is left is the carry-forward list at the end of that section (Supabase migrations 0020-0025 not yet run, quota / extra-message billing not built, Phase 5 billing go-live, etc.). Wherever an older section below says an audit item is "still open", that is stale: the LAST section is the source of truth. Billing/payments go-live work (Phase 5) is separate: see "WHAT TO DO NEXT (billing)".
>
> **Working-environment notes (learned in the B5 session):** (1) the full backend suite takes about 7 minutes, longer than a single 300 s tool call, so run it in the background and write to a log (`python -m pytest tests -q -p no:cacheprovider -W ignore > /tmp/full.log 2>&1 &`), then tail the log; (2) background servers do not survive between tool calls, so start the API and `vite preview` and run the Playwright check in the SAME call; (3) never `pkill -f "uvicorn ..."` from a shell whose own command line contains that text, it kills the shell; (4) Chromium for Playwright is already installed; (5) `npm ci` in `webapp/` is needed before `tsc`/`vite build` (the zip has no node_modules); (6) the e2e theme key is `wandor_theme` in localStorage; (7) the user wants an updated HANDOFF with every deliverable, plus the zip and a standalone `ui-<topic>-preview.html` for UI changes.

> **Billing/payments work: start at the last section, "WHAT TO DO NEXT (billing)".** It is the
> single up-to-date list of what is done, what is open, and what only the owner can decide.
> Older "still open" lists further up are annotated where later phases superseded them.

> **Roles plan steps 1-4 are ALL DONE (2026-11-03).** Read the last TWO sections: "roles plan steps 3 + 4: oversight + super-admin directory" and, after it, "notifications + oversight changes" (which removed 'last active', paged the admin inbox, and added the notification rules and admin announcements). What is still open is listed at the end of that section.
> **Latest (2026-11-03): institute dashboard redesign integrated** - see the LAST section, "Follow-up session: Claude (institute dashboard integrated, 2026-11-03)". It comes after the parent-communication and late-attendance sessions listed just above it.

> **Latest (2026-11-01): security + frontend review, then the cheap fixes were implemented.** The review
> and its full findings list are in "Follow-up session: Claude (security + frontend review, 2026-11-01)";
> what was fixed and what is still open is in the LAST section, "Follow-up session: Claude (review fixes
> implemented, 2026-11-01)".
> After that: login loading screen ("Follow-up session: Claude (login loading screen, 2026-11-01)"), then UI polish ("Follow-up session: Claude (UI polish, 2026-11-01)"), then the dashboard redesign made functional ("Follow-up session: Claude (dashboard redesign review + live-backend verification, 2026-11-01)"), then the teacher dashboard redesign from the owner's HTML prototype ("Follow-up session: Claude (teacher dashboard redesign integrated, 2026-11-01)"), then its owner-requested rework ("Follow-up session: Claude (teacher dashboard: live data + per-student details, 2026-11-01)"), then the student dashboard ("Follow-up session: Claude (student dashboard integrated, 2026-11-01)"), then the parent dashboard (LAST section, "Follow-up session: Claude (parent dashboard integrated, 2026-11-01)").

Purpose: paste this into a fresh AI session (or read it yourself later) to pick up
exactly where this session left off, with zero missing context.

> **Standing rule for every AI session working on this repo:** update this file
> before ending your turn on any change — new feature, bug fix, redesign, whatever.
> Append a new `## Follow-up session: <short name>` section (don't rewrite history
> above it) covering: what was asked, what changed and where, how it was verified,
> and what's left open/not done. This file already had one undocumented gap once
> (see the note partway down) — don't let that happen again. If you're an AI reading
> this and about to finish a turn that touched code, updating this file is part of
> finishing the turn, not an optional extra step.

> **Standing rule for UI changes (owner request, 2026-11-01):** every time a UI change or update is delivered,
> hand over THREE things: (1) the updated main zip with the changes inside it, (2) the updated `HANDOFF.md`,
> and (3) a standalone preview clone of the changed UI as a single `.html` file OUTSIDE the zip (same folder as
> the zip, e.g. `ui-<topic>-preview.html`, also copied to the zip root) that opens by double-click with no
> server, no login and no backend, so the owner can check how it looks and behaves. Make the preview from the
> real CSS (inline `webapp/src/index.css` and the component CSS), add small demo buttons for states that are
> hard to reach (loading, empty, error, dark mode), and say in the reply which file to open. If a change cannot
> be previewed statically, say so and explain how to see it. See `ui-polish-preview.html` and
> `loading-preview.html` for examples.

## What this session did: Phase 1 fixes

Starting point was a skeleton with real gaps — this pass closed all of them.

### 1. Students router (was entirely missing)
There was no way for a teacher to add a student at all. Added `app/routers/students.py`:
- `POST /students` — create student, teacher sets an initial PIN/password
- `GET /students`, `GET /students/{id}` — list/fetch, scoped to teacher's institute
- `POST /students/{id}/set-password` — reset PIN, or activate login for students who
  existed before auth was added (their `hashed_password` was null)
- `DELETE /students/{id}`

### 2. Student auth (was stubbed with raw `student_id` param)
- `models.py`: added `Student.hashed_password` (nullable — null means login not activated)
- `auth.py`: `create_access_token` now takes a `role` ("teacher" or "student"), embedded
  in the JWT. Added `get_current_student` dependency, separate from `get_current_teacher`.
  A teacher token cannot be used to authenticate as a student and vice versa, even though
  both use the same signing secret — the `role` claim is checked on every decode.
- `routers/auth.py`: added `POST /auth/student-login` (phone + PIN)
- `routers/tests.py`: `start_attempt`, `submit_attempt`, `flag_attempt` all now require
  `get_current_student` instead of trusting a client-supplied `student_id`. Test lookup
  is scoped to the student's own `institute_id`; attempt lookups are scoped to the
  authenticated student's own attempts.

**Frontend impact:** the webapp/Android app needs a student login screen calling
`POST /auth/student-login`, storing the returned bearer token, and sending it on
`/tests/*` calls (currently `TakeTest.tsx` likely still passes a raw student_id somewhere
— check that file before wiring this up).

### 3. File upload endpoint (was missing — doc-locked tests assumed a pre-existing URL)
- `app/services/storage.py` — new. Abstraction with two backends:
  - `local` (default): saves to disk under `UPLOAD_DIR`, served via `/uploads` static
    mount added in `main.py`. Fine for single-instance dev/MVP only — breaks once you
    run multiple backend instances behind a load balancer (files only exist on one box).
  - `s3`: any S3-compatible store (real AWS, Cloudflare R2, Backblaze B2). Set
    `STORAGE_BACKEND=s3` + fill in `S3_*`/`AWS_*` env vars. Switching backends never
    touches the router — only `.env` changes.
- `app/routers/uploads.py` — new. `POST /uploads/test-document` (teacher-only, PDF/PNG/JPEG,
  25MB cap). Returns a URL to pass straight into `POST /tests/document`.

**Before going to production:** switch `STORAGE_BACKEND` to `s3` — local disk storage is
explicitly a dev-only shortcut.

### 4. Attendance tracking (didn't exist)
- `models.py`: new `AttendanceRecord` table — `class_session_id` + `student_id` +
  `present` + who marked it and when.
- `app/routers/attendance.py` — new:
  - `POST /attendance/mark` (teacher) — bulk upsert attendance for a whole class session
  - `GET /attendance/class/{class_session_id}` (teacher) — roster for one session
  - `GET /attendance/student/{id}/summary` (teacher) — % attendance for one student
  - `GET /attendance/me/summary` (student) — powers the eventual parent/student dashboard

This is intentionally **rule-based, not LLM-backed** — same deterministic-first
philosophy as GymCoach Studio's engines. Attendance %, rank, fee logic etc. should never
route through an LLM call; only `mcq_gen.py` should.

### 5. Real MCQ generation (was a stub returning placeholder text)
- `app/services/mcq_gen.py` — now calls the Anthropic API (`claude-sonnet-4-6`) with a
  strict JSON-only prompt, validates the response shape (drops any malformed question,
  rejects `correct_option` values outside a/b/c/d), and **falls back to the old
  placeholder stub** if `ANTHROPIC_API_KEY` is unset or the call/parse fails for any
  reason — test creation never hard-fails because of this.
- This is the **one** intentionally non-deterministic/LLM piece in Wandor, mirroring
  GymCoach's "Trainer Review stays on Gemini, everything else goes deterministic" split.

### 6. Alembic migrations (didn't exist)
- Scaffolded `alembic/` via `alembic init`, wired `env.py` to import `app.database.Base`
  and `app.models` so `target_metadata` is populated and autogenerate works going
  forward, and pulls `DATABASE_URL` from `.env`/`Settings` instead of hardcoding in
  `alembic.ini`.
- `alembic/versions/0001_initial_schema.py` — **hand-written**, not autogenerated,
  because no live Postgres instance was reachable in the sandbox this was built in.
  It mirrors `models.py` exactly as of this commit (including the new
  `hashed_password` column and `attendance_records` table). **Run `alembic check` or
  diff it against a real DB before trusting it blindly in production** — hand-written
  migrations are more error-prone than autogenerated ones.
- `main.py` still calls `Base.metadata.create_all()` on startup for fast local dev —
  comment added clarifying migrations are the source of truth for anything
  staging/production (`alembic upgrade head`).

### Also fixed
- Confirmed `admin.py`/`students.py` stale `.pyc` files (flagged in a prior session)
  were **not** a live bug — `main.py` never imported them, they were just leftover
  compiled artifacts from an earlier version. `students.py` now exists for real as
  part of this fix pass; `admin.py` remains genuinely not built (see roadmap below).

## Verified working
- All modified/new `.py` files compile cleanly (`python -m py_compile`)
- Full app imports successfully end-to-end (`from app.main import app`) with sqlite
  swapped in for a quick smoke test — all 7 routers (auth, classes, tests, payments,
  students, attendance, uploads) register correctly, plus the `/uploads` static mount
- Not tested: an actual Postgres instance, real Anthropic API call, real S3 upload —
  none of these were reachable from the sandbox. Test all three before deploying.

## requirements.txt / .env.example additions
- `anthropic==0.39.0`, `boto3==1.35.36`, `alembic==1.13.3` added to requirements.txt
- `.env.example` documents `ANTHROPIC_API_KEY`, `STORAGE_BACKEND`, `UPLOAD_DIR`,
  `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_PUBLIC_BASE_URL`, `AWS_ACCESS_KEY_ID`,
  `AWS_SECRET_ACCESS_KEY`

## What's NOT done yet (per the earlier roadmap discussion)
Phase 1 fixes are complete. Still ahead, roughly in priority order:
- **Phase 2**: multi-tenant `institute_id` scoping is already present on all models
  (good — was built in from the start), but white-label branding config isn't. WhatsApp
  notify (`notify.py`) exists but should be extended. Parent-specific read-only role
  doesn't exist yet (student role does now). Real payment gateway webhook handling
  needs checking — `Payments.tsx` + `routers/payments.py` weren't touched this session.
- **Phase 3**: topic-wise wrong-answer analytics, batch-relative rank/percentile,
  adaptive difficulty — all planned as deterministic rule-based logic, not LLM calls.
  None built yet.
- **Phase 4**: admin panel per institute, tiered plan gating (the `Institute.plan` field
  exists in the model but nothing reads it to gate features yet).
- **Phase 5**: local language toggle, live class embed (Jitsi), further polish.

## Frontend note
This entire session was backend-only. `webapp/` (React) has not been touched — Login.tsx,
TakeTest.tsx etc. still need wiring to the new student-auth flow and file upload flow
described above. Per the earlier plan (vertical-slice, not backend-then-frontend), the
next session should wire student auth into `Login.tsx`/`TakeTest.tsx` before moving to
the next backend feature.

---

## Follow-up session: frontend student-auth wiring (time-boxed, small scope)

Done, given limited time remaining:

- `api/client.ts`: added `studentLogin()`, `logout()`, `getRole()`. Fixed
  `startTestAttempt()` — it used to pass a raw `student_id` as a query param, which the
  **backend no longer accepts** since `start_attempt` now requires a student bearer token
  (`get_current_student`). This would have been a live break against the new backend if
  left unfixed. Also added `createStudent`, `listStudents`, `uploadTestDocument`,
  `markAttendance`, `getClassAttendance`, `myAttendanceSummary` client functions for the
  new backend endpoints (not yet wired into any page UI — just available to call).
- `pages/StudentLogin.tsx`: new page, phone + PIN form, calls `studentLogin()`.
- `pages/TakeTest.tsx`: removed the `wandor_student_id` localStorage hack, now calls
  `startTestAttempt(testId)` with no second argument — the token carries identity.
- `main.tsx`: added `/student-login` route. `/test/:testId` was previously **completely
  unprotected** (any visitor, logged in or not, could hit it) — now gated by a
  `StudentProtected` wrapper that checks both `isLoggedIn()` and `getRole() === 'student'`,
  so a teacher's token being present doesn't grant access (the backend would reject it
  anyway, but the frontend now fails fast with the right redirect instead of a confusing
  401 after the page half-loads).

### Not done yet in the frontend (next session should pick up here)
- No student signup/self-registration screen — students are still only created by a
  teacher via `POST /students` (by design, per the model), but there's no teacher-facing
  UI for that yet. `Dashboard.tsx` doesn't have an "add student" form.
- `uploadTestDocument()` client function exists but isn't wired into any "create document
  test" UI yet — a teacher currently has no screen to upload a PDF and get the
  `document_url` to pass into test creation.
- Attendance client functions (`markAttendance`, `getClassAttendance`,
  `myAttendanceSummary`) exist but have zero UI — no attendance-marking screen for
  teachers, no "my attendance %" view for students.
- `Dashboard.tsx` wasn't touched — still teacher-only, no student-facing dashboard exists
  (student login currently only unlocks `/test/:testId`, nothing else).
- Not tested against a running dev server (no network access to npm registry beyond
  what's allow-listed, and no backend running in this sandbox) — TypeScript syntax was
  checked with `tsc --noEmit -p tsconfig.json`, which passed cleanly on all edited files
  (one pre-existing, unrelated `import.meta.env` type error on line 5 of `client.ts`,
  present before this session's changes too - not something introduced here).

### Suggested next step
Wire `uploadTestDocument` + `createStudent`/`listStudents` into `Dashboard.tsx` (or a new
`ManageStudents.tsx` page) so a teacher has a real workflow: add students → schedule
class → mark attendance → create test (MCQ or upload+document). That's the minimum to
demo one full teacher-side loop end to end.

---

## Note: undocumented gap before the next session below

The zip handed into the next session already contained `ManageStudents.tsx`,
`MarkAttendance.tsx`, `StudentHome.tsx`, `ParentLogin.tsx`, `ParentDashboard.tsx`, a
`parents.py` router, `Student.parent_pin_hash`, and `uploadTestDocument` wired into
`CreateTest.tsx` — all of which cover most of the "Not done yet" list right above this
note. None of that work is documented anywhere above. Whoever picks this up next should
be aware the written history has a gap: real feature work happened between the last
entry above and the session below, with no handoff notes for it. Read the actual code,
not just this file, before assuming you know the full state.

---

## Follow-up session: role-select landing page + logout fix

**Problem reported:** opening the site always dropped straight into the teacher login
screen, with no way to choose teacher/student/parent up front.

- `pages/RoleSelect.tsx` — new. Landing page with **Teacher** / **Institute owner**
  buttons, and a **Student** button that reveals **Student login** / **Parent login**
  as a sub-choice.
- `main.tsx`:
  - Root `/` no longer renders `Dashboard` directly. New `HomeRoute` component: if
    logged out, renders `RoleSelect`; if logged in, redirects straight to whichever
    dashboard matches the stored role (teacher → `Dashboard`, student → `/home`,
    parent → `/parent`, institute_admin → `/institute`) — so an already-logged-in
    visitor doesn't see the picker every time.
- `components/Layout.tsx` — `handleLogout()` used to `navigate()` back to the
  role-specific login page (e.g. teacher logout → `/login`), which reproduced the
  original bug one click later. Now logout always sends everyone back to `/` (the
  picker), regardless of role.

Verified: `tsc --noEmit -p tsconfig.json` clean on all edited/new files.

---

## Follow-up session: institute-admin login + dashboard

**Feature requested:** an institute-owner dashboard/login, separate from teacher
login — for managing the institute's own settings and teacher roster. (Confirmed with
the user first: no platform-wide super-admin role exists anywhere in this codebase —
this is institute-owner scope only, one level up from `Teacher.is_owner`, not a
cross-institute admin panel.)

### Backend
- `models.py` — `Institute.hashed_password` (nullable; null = institute-admin login
  not yet activated — same pattern as `Student.hashed_password` /
  `Student.parent_pin_hash`). Deliberately a **separate credential from any Teacher
  row**, not the teacher login with extra permissions unlocked.
- `auth.py` — new `institute_oauth2_scheme` + `get_current_institute_admin`
  dependency, isolated the same way `get_current_parent` is: an institute token's
  `role` claim is `institute_admin`, so it can never be swapped in as a teacher/
  student/parent token or vice versa.
- `schemas.py` — `InstituteLogin`, `InstituteOut`, `InstituteUpdate`,
  `TeacherCreate`, `TeacherOut`.
- `routers/auth.py` — `POST /auth/institute-login` (owner_phone + password).
- `routers/institute.py` — new. All endpoints scoped to the authenticated institute:
  - `GET /institute/me`, `PATCH /institute/me` (name only — plan is a billing
    concern, not self-serve from here)
  - `GET /institute/teachers`, `POST /institute/teachers`,
    `DELETE /institute/teachers/{id}`
- `main.py` — registered the new router.
- `alembic/versions/0003_add_institute_admin_password.py` — adds
  `institutes.hashed_password`.
- `scripts/set_institute_password.py` — **there's still no institute self-signup
  flow**, so this CLI is the only way to activate (or reset) an institute-admin
  password right now: `python -m scripts.set_institute_password --phone <owner_phone>
  --password <new_password>`. The institute row itself also has to already exist in
  the DB (created directly, e.g. via a one-off `Institute(...)` insert) — there's no
  endpoint that creates one yet.

### Frontend
- `pages/InstituteLogin.tsx` — phone + password form, same shape as `Login.tsx`.
- `pages/InstituteDashboard.tsx` — edit institute name, add/remove teachers (list +
  create form + remove button), same visual conventions as `ManageStudents.tsx`.
- `api/client.ts` — `instituteLogin`, `getInstitute`, `updateInstitute`,
  `listInstituteTeachers`, `createTeacher`, `deleteTeacher`. `getRole()`'s return
  type now includes `'institute_admin'`.
- `main.tsx` — `/institute-login`, `/institute` (protected) routes.
- `RoleSelect.tsx` — added "Institute owner" as a third top-level button.

**Verified:** backend `py_compile` on all edited/new files, full `from app.main import
app` smoke test with SQLite confirming all routes register (including the two new
`/institute/*` and `/auth/institute-login` routes), and an end-to-end test of the
bootstrap script against a throwaway SQLite DB (create institute row → set password →
confirms it persists). Frontend: `tsc --noEmit -p tsconfig.json` clean. Confirmed
working end to end against the user's real local dev setup (SQLite, not Postgres) in
this session — migration applied (`alembic stamp 0002` then `alembic upgrade head`,
since the DB predated `alembic_version` tracking), institute row created, password set,
login confirmed working by the user.

### Not done yet
- No nav links for the `institute_admin` role in `Layout.tsx` — only a Logout button.
  Fine while `InstituteDashboard` is the only institute-admin page, but add nav entries
  here if more institute-admin pages get built (billing, plan management, etc.).
- No institute self-signup flow — institutes and their admin passwords are both
  currently created by hand (DB insert + the CLI script). Whoever builds a real signup
  flow should retire `scripts/set_institute_password.py`'s role as the only path in.
- Plan (`Institute.plan`) is still not gated anywhere — `InstituteUpdate` deliberately
  excludes it (billing concern), but nothing reads it to restrict features either, same
  gap noted in the original Phase 4 roadmap below.
- Not tested against a real production Postgres instance, only SQLite.

### Suggested next step
Either build the institute self-signup flow (create `Institute` + set
`hashed_password` in one request) to retire the manual DB/CLI bootstrap, or move on to
the original Phase 3/4 roadmap below (analytics, plan gating) — both are still open.

---

## Follow-up session: attendance % badge on the teacher's student roster

**Feature requested:** quick add-on, teacher-facing. No backend changes needed — this
reused the existing `GET /attendance/student/{id}/summary` endpoint that already backed
the student/parent dashboards.

- `api/client.ts` — new `studentAttendanceSummary(studentId)`.
- `pages/ManageStudents.tsx` — after the roster loads, fires one summary request per
  student and renders an attendance-% badge next to the existing login-status badge
  (muted/grey styling if under 75%, reusing the existing `.badge-muted` CSS class — no
  new styles added).

**Known limitation, intentional for now:** this is N+1 requests (one per student in the
roster), not a bulk call. Fine for typical coaching-centre roster sizes. If this ever
needs to scale to a roster of hundreds shown on one screen, add a bulk
`GET /attendance/summary?institute_id=...` endpoint instead of looping per-student calls
from the frontend — flagged inline in the code with a comment at the call site.

**Verified:** `tsc --noEmit -p tsconfig.json` clean. Not manually click-tested by the
user yet in this session — worth confirming a student with zero marked attendance
renders `0% attendance` correctly rather than silently showing no badge.

---

## Follow-up session: frontend visual design pass ("the roll-call register")

**Requested:** a real design pass on the existing pages (colors/layout/polish), not new
pages/screens — user plans to keep upgrading the frontend incrementally as more
features land, starting from this visual baseline.

**Direction:** grounded in the physical attendance ledgers/marksheets Indian tuition
centres already keep, not a generic SaaS look. Deliberately avoided the three
AI-design-default clusters (cream+serif+terracotta, near-black+neon accent, broadsheet
hairline-rule layout).

- **Color:** warm register-paper background (`--paper`), deep chalkboard-green nav bar
  (`--chalkboard`), stamp-red (`--stamp-red`) used sparingly for alerts/margin-rule/
  active-tab-underline, muted olive-brown for secondary text.
- **Type:** Zilla Slab for headers (official-document/register feel), IBM Plex Sans for
  body/UI, IBM Plex Mono for anything data-like — phone numbers, ids, dates, and
  especially the attendance-% badges added last session. Loaded via Google Fonts in
  `index.html`.
- **Signature element:** status badges (`.badge`) render as rotated rubber ink-stamps —
  border instead of fill, uppercase spaced mono type, slight rotation — rather than flat
  pills. Cards (`.card`) carry a faint ruled-paper background (repeating horizontal
  lines) and a red left-margin rule, like a notebook page.

**Files changed:**
- `index.css` — full rewrite (token system + every shared class: card, badge, button,
  nav, table, form controls).
- `index.html` — added the three Google Fonts.
- `components/Layout.tsx` — wrapped nav content in a new `.nav-inner` div so it stays
  centered inside the now-full-width chalkboard bar; fixed the logout button's contrast
  against the dark nav (it inherited the light-background ghost-button style before).

**Why so few files:** every page (`Dashboard`, `ManageStudents`, `Login`,
`InstituteDashboard`, etc.) already consumes the shared classes above rather than
one-off styles, so the whole app re-skins from this one CSS pass. No page component
logic changed.

**Verified:** `tsc --noEmit -p tsconfig.json` and `vite build` both clean. **Not
visually eyeballed by either the user or this session** — there's no way to screenshot
the user's live browser from here. The user was told to run `npm run dev` and look
before building more on top of this baseline.

### Not done yet
- No actual screenshot/visual QA happened. If contrast, spacing, or the ruled-card
  look reads badly in a real browser, that needs to be reported back and fixed before
  more features get styled to match it.
- Page-specific layout choices (e.g. `RoleSelect.tsx`'s inline `style={{ background:
  'var(--surface)', ... }}` overrides for its secondary buttons) still exist as inline
  styles rather than shared classes — harmless today since the token values they
  reference still resolve correctly, but worth folding into proper classes if that
  pattern gets repeated elsewhere.

### Suggested next step
Get visual confirmation from the user first. After that, either keep going down the
Phase 3/4 roadmap (analytics, plan gating, institute self-signup), or do page-specific
design polish now that the shared token system exists (e.g. a more tailored empty-state
illustration/copy per page, per the frontend-design skill's guidance on treating
emptiness as a moment for direction).

---

## Follow-up session: CSV bulk import, fee reminder scheduler, analytics endpoints

Picked up 3 items from "Not done yet"/Phase 3 roadmap. All backend changes tested
end-to-end with FastAPI TestClient against a temp SQLite file DB.

### 1. CSV bulk student import
- `routers/students.py`: `POST /students/bulk-import` (teacher-only, multipart CSV).
  Columns: `name`, `phone` (required), `parent_phone`, `batch`, `password` (optional,
  defaults to last 4 digits of phone). Dedupes against existing institute students AND
  within the same file, by phone. Never partial-fails a whole request — bad/duplicate
  rows are skipped and reported per-row, good rows still get created.
- `schemas.py`: `StudentBulkImportRow`, `StudentBulkImportResult`.
- Frontend: `api/client.ts` → `bulkImportStudents()`; wired into `ManageStudents.tsx`
  with a file input + result summary (created/skipped counts + per-row skip reasons).

### 2. Fee reminder scheduler
- `app/services/fee_reminders.py` — new. `send_due_fee_reminders()` finds every unpaid
  `FeeRecord` due within `FEE_REMINDER_DAYS_BEFORE` days (default 3) or already overdue,
  notifies the student (+ parent if `parent_phone` set) via the existing `notify()`
  service, and dedupes so the same fee is never reminded twice in one calendar day.
- `models.py`: new `FeeRecord.last_reminder_sent_at` column (dedupe marker) —
  **migration `0004_add_fee_reminder_sent_at.py` added, needs `alembic upgrade head`**.
- `database.py`: new settings — `fee_reminder_enabled` (default True, kill switch),
  `fee_reminder_days_before` (default 3), `fee_reminder_hour` (default 9, UTC).
- `main.py`: `BackgroundScheduler` (APScheduler, already in requirements.txt) started/
  stopped on FastAPI startup/shutdown events, cron-triggered daily at
  `fee_reminder_hour`.
- Not yet exposed as an API endpoint (no manual "send reminders now" trigger, no way
  to view reminder history from the dashboard) — pure background job for now.

### 3. Analytics endpoints (Phase 3 item)
- `GET /attendance/batch/{batch}/analytics` (teacher) — per-student attendance % for
  every student in a batch, sorted lowest-first so at-risk students surface
  immediately, plus a batch average. 404s if the batch has no students.
- `GET /tests/{test_id}/analytics` (teacher) — per-question correct-rate breakdown
  across submitted attempts only, `is_weak` flag on any question under 50% correct
  (`WEAK_QUESTION_THRESHOLD_PCT` in `routers/tests.py`), average score/pct, sorted
  worst-question-first. Malformed/legacy `TestAttempt.answers` JSON is skipped rather
  than 500ing the whole report.
- `schemas.py`: `StudentAttendanceRow`, `BatchAttendanceAnalytics`, `QuestionStat`,
  `TestAnalytics`.
- Frontend: `api/client.ts` → `batchAttendanceAnalytics()`, `testAnalytics()`.
  `batchAttendanceAnalytics` wired into `ManageStudents.tsx` (enter a batch name, view
  sorted attendance list). `testAnalytics` client function added but **not yet wired
  into any test-results page** — no UI surfaces weak questions or score breakdown yet.

### Not done yet
- Migration `0004` not yet run against the user's real dev DB — run
  `alembic upgrade head` before the fee reminder feature will work (the column doesn't
  exist yet without it).
- Remaining Phase 3/4 items untouched: batch-relative rank/percentile, adaptive
  difficulty, plan gating, white-label branding, institute self-signup.
- `tsc --noEmit` clean on all edited/new frontend files. Not visually eyeballed in a
  real browser by either the user or this session.

---

## Follow-up session: test-analytics UI + manual fee-reminder trigger

Closed the two gaps left open at the end of the last session.

- `pages/CreateTest.tsx`: each mcq_auto test in the list now has a "View analytics"
  toggle (document tests don't get one - no `Question` rows to analyze). Expands a
  panel showing attempt count, average score, weak-question count, and a per-question
  correct-rate breakdown (worst first), using the existing `GET /tests/{id}/analytics`
  endpoint via the new `testAnalytics()` client function.
- `routers/payments.py`: `POST /payments/send-reminders-now` (teacher-only) - manual
  trigger for the daily cron job. **Scoped to the calling teacher's own institute** -
  `services/fee_reminders.py`'s `send_due_fee_reminders()` now takes an optional
  `institute_id` filter (`None` = global sweep, used by the cron job; a specific id =
  scoped sweep, used by this endpoint) so triggering it can never touch another
  institute's fee records. Verified with a two-institute test: triggering from
  institute A's teacher token only checked institute A's fee record, not institute B's.
- `api/client.ts`: added `testAnalytics()`, `sendFeeRemindersNow()`.
- `send-reminders-now` client function exists but **isn't wired into any UI yet** - no
  button on `Payments.tsx` to trigger it manually. Next session could add one there.

Verified: all four backend TestClient scripts from the previous session re-ran clean
(bulk import, fee reminder dedupe, batch attendance analytics, test analytics), plus a
new cross-institute scoping test for the manual trigger. `tsc --noEmit -p tsconfig.json`
clean on all edited files.

### Not done yet
- No UI button for `sendFeeRemindersNow()` - client function only.
- Migration `0004` still not run against the user's real dev DB (see above, unchanged).
- Same remaining Phase 3/4 roadmap items as before (rank/percentile, plan gating,
  white-label branding, institute self-signup), plus none of the new UI has been
  visually eyeballed in a real browser yet.




---

## Follow-up session: signup feature (teacher + institute self-signup, batch-scoped student adding)

**Feature requested:** replace the login-only flow (all accounts previously created by
direct DB insert or by another role) with real signup for teachers and institutes.
Students and parents deliberately still have no self-signup path - only a teacher or
institute admin can create those logins. Also: institute-affiliated non-owner teachers
should only be able to add students to a batch they're explicitly assigned to;
independent teachers and institute owners stay unrestricted.

### Backend
- `models.py` - new `TeacherBatchAssignment` table (`teacher_id`, `batch`). Independent
  teachers (`Teacher.institute_id is None`) and owners (`Teacher.is_owner`) are never
  scoped by it - the table only matters for a non-owner, institute-affiliated teacher.
- `schemas.py` - `TeacherSignup`, `InstituteSignup`, `BatchAssignmentSet`; `TeacherCreate`
  gained `batches: List[str] = []`, `TeacherOut` gained `batches: List[str]`.
- `routers/auth.py`:
  - `POST /auth/teacher-signup` - creates an INDEPENDENT teacher (`institute_id=None`,
    `is_owner=False`). No institute field on the schema on purpose - a teacher can't
    self-attach to an institute here; that binding only ever happens the other
    direction (an institute admin adding them).
  - `POST /auth/institute-signup` - creates the `Institute` row and activates its
    password in one request. Replaces the old manual DB-insert +
    `scripts/set_institute_password.py` bootstrap as the primary path in - the script
    still works as an admin fallback but isn't the only way in anymore.
- `routers/institute.py`:
  - `POST /institute/teachers` now accepts `batches` and creates
    `TeacherBatchAssignment` rows for non-owner teachers (ignored, not rejected, when
    `is_owner=True`).
  - `PUT /institute/teachers/{id}/batches` - full-replacement reassignment.
  - `POST /institute/students`, `GET /institute/students` - institute admin can add/
    list students directly, unscoped by batch (unlike a non-owner teacher).
- `routers/students.py` - new `_assert_can_add_to_batch(teacher, batch, db)` helper,
  called from both `create_student` and per-row inside `bulk_import_students` (bad-batch
  rows are skipped-and-reported, same pattern as other bad rows, not a hard 403 for the
  whole file).
- `alembic/versions/0005_add_teacher_batch_assignments_and_signup.py` - new table only;
  no column changes needed on existing tables (`Teacher.institute_id` and
  `Institute.hashed_password` were already nullable, which is what makes independent
  teachers and self-service institute signup possible without a schema change there).

### Frontend
- `api/client.ts` - `teacherSignup()`, `instituteSignup()`, `setTeacherBatches()`,
  `listInstituteStudents()`, `createInstituteStudent()`; `createTeacher()`'s payload
  type gained `batches?: string[]`.
- `pages/TeacherSignup.tsx`, `pages/InstituteSignup.tsx` - new, same visual conventions
  as `Login.tsx`/`InstituteLogin.tsx`.
- `main.tsx` - `/teacher-signup`, `/institute-signup` routes.
- `Login.tsx` / `InstituteLogin.tsx` - added "sign up" links.

**Verified:**
- Backend: `py_compile` clean on all edited files; full `FastAPI TestClient` script
  covering the whole matrix - institute signup (+ duplicate-phone rejection),
  independent teacher signup + free student-add to any batch, institute-created
  non-owner teacher blocked from an unassigned batch and allowed into an assigned one,
  institute owner teacher unrestricted, institute admin direct student-add, and batch
  **reassignment taking effect immediately** (old batch blocked, new batch allowed
  right after a `PUT .../batches` call). All assertions passed.
- Frontend: `tsc --noEmit -p tsconfig.json` and `npm run build` both clean.
- Not tested: real Postgres (migration 0005 only verified by inspection against the
  0004 pattern, not run against a live DB), and none of the new UI has been visually
  eyeballed in a browser.

### Not done yet / open questions for next session
- **Password change / settings feature is intentionally NOT part of this pass** -
  explicitly deferred by the user to be designed together as its own "settings"
  feature later. `SetStudentPassword`/`SetParentPin` already let a *teacher* reset a
  *student's* password, but there's still no self-service "change my own password"
  for teachers, students, or institute admins.
- **No teacher-facing UI for `batches`** - `TeacherCreate`'s `batches` field and
  `setTeacherBatches()` exist and are tested at the API level, but `InstituteDashboard.tsx`'s
  "add teacher" form doesn't have a batch-picker input yet, and there's no UI to view/
  edit an existing teacher's assigned batches. Next session should wire this in.
- **No UI for institute-direct student adding** - `createInstituteStudent()` /
  `listInstituteStudents()` exist as client functions only; `InstituteDashboard.tsx`
  has no "add student" section yet (mirrors the teacher-side `ManageStudents.tsx` gap
  that existed for institute students specifically).
- **Independent teacher who later joins an institute isn't reconciled** - if a teacher
  signs up independently (`institute_id=None`) and an institute admin later wants to
  bring them on board, there's no merge/claim flow - the admin would have to create a
  brand-new `Teacher` row via `POST /institute/teachers` with a different phone,
  leaving the original independent account orphaned. Flagged, not solved.
- **Batch names are free-text strings everywhere** (`ClassSession.batch`,
  `Student.batch`, `TeacherBatchAssignment.batch`) - a typo when assigning a teacher to
  "Class 10A" vs typing "class 10 a" elsewhere silently creates a mismatch with no
  validation catching it. Worth considering a real `Batch` model with an id, at some
  point, instead of matching on raw strings.
- No self-signup for students/parents was added, by design, per the user's explicit
  requirement.

---

## Follow-up session: theme redesign — "the question paper"

**Why:** the previous theme ("the admit card," navy/amber) read as bland/generic
corporate palette despite the ticket-concept details in the CSS comments — the
personality was too subtle to register at a glance. Also caught: HANDOFF.md's
"roll-call register" description didn't match what was actually live in `index.css`
("the admit card") — theme got swapped at some point without a log entry. This entry
is that log.

**New direction:** "the question paper" — grounded in the fact that Wandor runs real
MCQ tests, not decoration bolted on. Pale exam-paper background with a faint ruled-line
texture, exam-board ink-blue (`#1f3f8f`) as the working accent, highlighter-yellow
(`#f2c94c`) used ONLY for flag states (overdue fees, weak questions, unmarked
attendance) so it stays meaningful instead of decorative.

**Signature element:** the OMR bubble (`.omr-option` / `.omr-bubble` in `index.css`) -
a real answer-sheet fill-in-the-circle control wrapping a visually-hidden native
radio/checkbox (keeps keyboard nav + screen readers working). Square variant
(`.omr-bubble.square`) for binary present/absent marks so it doesn't read as
"pick one of many" the way the round MCQ bubble does. Applied to:
- `pages/TakeTest.tsx` - MCQ answer options (was plain `<input type=radio>`)
- `pages/MarkAttendance.tsx` - present/absent checkbox (was plain `<input type=checkbox>`)

**Logo/brand mark:** "W" set in Castellar (`.brand-mark`, `.brand-word` in
`index.css`), a Roman-inscriptional-capitals face - fits the exam-board gravitas
concept well. Castellar is Monotype-owned and NOT on Google Fonts (a request to add it
was filed and closed) - no legit free CDN hosts it. It's referenced first in the font
stack so it renders correctly for the many people who already have it system-installed
(ships with Windows/MS Office), falling back to a small-caps serif that apes the same
look for everyone else - never looks broken either way. If guaranteed identical
rendering across every device matters later, that means buying a Castellar license or
picking a genuinely-free lookalike (checked: "Kastellar" is one option, not verified
for quality/license terms here).

Applied the wordmark across `components/Layout.tsx` (in-app nav) and all 7 pre-login
pages (`RoleSelect`, `Login`, `TeacherSignup`, `InstituteSignup`, `InstituteLogin`,
`StudentLogin`, `ParentLogin`).

**Other CSS changes worth knowing:**
- Font stack swapped: `Space Grotesk`/`Inter` → `Archivo` (headings) + `IBM Plex Sans`
  (body) + `IBM Plex Mono` (kept, for data - roll numbers, dates, table cells).
- `--line` var renamed to `--rule` throughout (ruled-paper metaphor). One inline usage
  in `TakeTest.tsx` (`var(--line)` on the locked-test iframe border) updated to match -
  would've silently fallen back to browser default border color otherwise.
- Card corners went from `border-radius: 8px` → `3px` (`--radius`) - sharp, like an
  official document, not a soft app card.
- New `.instructions-box` component - the boxed "INSTRUCTIONS" header pattern real
  exam papers open with. Not yet applied to any page - available for empty
  states/page intros next session.

**Verified:** `tsc --noEmit` clean, `vite build` clean (6.39kB CSS, no errors). Not
verified: actually rendered in a browser. No screenshot/browser tool was available this
session - don't trust this is visually right until someone runs `npm run dev` and
looks.

### Not done yet
- `.instructions-box` pattern built but unused - candidate for `Dashboard.tsx` and
  other pages' empty states.
- OMR bubble styling only applied to the two spots above - other binary/choice UI in
  the app (if any exists elsewhere, e.g. role toggles) wasn't audited for consistency.
- No favicon/app-icon file generated from the new "W" mark yet - `.brand-mark` is
  in-page only, `index.html`'s `<link rel="icon">` (if any) wasn't touched.

---

## Follow-up session: WhatsApp notification coverage

**Context:** `services/notify.py` (WhatsApp Cloud API + Twilio SMS fallback) and the
daily fee-reminder job already existed. This session covered every remaining piece
that was either half-wired (backend done, no UI) or missing outright.

### 1. "Send reminders now" button — was dead code, now wired
`POST /payments/send-reminders-now` already existed backend-side with zero UI
hookup (a known gap from an earlier HANDOFF entry). Added the button to
`pages/Payments.tsx` - shows a "checked X, sent Y" summary after firing. No backend
changes needed here at all.

### 2. Class reschedule (cancellation alerts already existed)
Cancellation notifications were ALREADY implemented (`POST /classes/{id}/cancel` +
`_notify_batch`) - just no reschedule equivalent existed at all, and neither cancel
nor the class list had any frontend UI.
- Backend: new `POST /classes/{id}/reschedule` (`schemas.ClassReschedule`) - notifies
  the batch with BOTH old and new time in one message (a bare "new time" is easy to
  skim past). Rejects rescheduling a class that isn't currently `scheduled` (can't
  reschedule something already cancelled/completed - 400).
- Frontend: `pages/ScheduleClass.tsx` rewritten - now lists upcoming classes with
  Cancel and Reschedule buttons (was create-only before, no visibility into existing
  classes at all).
- No new DB columns - reuses `ClassSession.start_time`/`end_time`, no migration
  needed.

### 3. New notification types: attendance + test results
Neither existed before this session - `routers/attendance.py` and `routers/tests.py`
had zero notify() calls.
- **Attendance:** `POST /attendance/mark` now notifies a PARENT (only, not the
  student - they already know they were absent) whenever a mark comes in as
  `present: false`, if `parent_phone` is set. Runs as a background task, same
  fire-and-forget pattern as `_notify_batch`.
  **Known limitation:** fires on every absent mark including RE-marks (upsert calling
  `/mark` again for the same class/student still re-notifies if still absent) - could
  spam a parent if a teacher re-submits the same attendance sheet. Not fixed this
  session - would need to only notify on a present→absent transition, which means
  diffing against the existing record before overwriting it.
- **Test results:** `POST /tests/attempts/{id}/submit` now notifies the student AND
  parent (if set) with score/total/percent immediately after an `mcq_auto` test is
  scored. **Only fires for `mcq_auto`** - a `document_locked` test has no instant
  score (a teacher grades it manually, whenever that happens on their own timeline),
  so there's no natural moment to notify at submit time for that test type. Worth
  designing a separate "teacher publishes grade" trigger for document tests later.

**Verified:** `py_compile` clean; a `FastAPI TestClient` script with `notify()` mocked
(so no real WhatsApp/Twilio calls happen in tests) covering all three - reschedule
fires the right message and blocks on non-scheduled classes, attendance fires to the
parent phone specifically (not the student), test submission notifies both student and
parent with the right score. All assertions passed. Frontend: `tsc --noEmit` and
`npm run build` both clean.

### Not done this session
- Attendance re-mark spam (see limitation above).
- No "publish grade" flow/notification for `document_locked` tests.
- `TestAnalytics`'s UI hookup is a SEPARATE known gap (not WhatsApp-related, from an
  earlier HANDOFF entry) - still not done, wasn't in scope here.
- No notification preferences/opt-out anywhere - every parent with a phone on file
  gets every applicable alert, no per-institute or per-parent toggle.
- WhatsApp template names used (`class_rescheduled`, `attendance_absent`,
  `test_result`) are new on top of the existing `class_scheduled`/`class_cancelled`/
  `fee_reminder` ones - these need to actually exist as APPROVED templates in Meta's
  WhatsApp Business dashboard before they'll work outside the 24h free-form window.
  Nothing in code checks whether a template is actually approved - `notify()` will
  just fail silently (falls back to SMS) if it isn't.

---

## Follow-up session: pre-fixes + MCQ→teacher-authored + batch-scoped tests

**Tasks asked for:** (A1 delete, A2 lenient, A3 all) — the scope-decisions session's
items 0, 0b, partial-1, partial-4, plus four pre-existing bugs from the audit session.

### Pre-fix 1: commit floating uncommitted work — DONE
The entire "WhatsApp notification coverage" session had never been committed
(`attendance.py`, `classes.py`, `tests.py`, `schemas.py`, `client.ts`, `Payments.tsx`,
`ScheduleClass.tsx`, `HANDOFF.md`). Committed as-is before touching anything else,
as the audit session instructed. Commit: `fdeaa2cb`.

### Pre-fix 2 / Item 1 partial: cross-tenant login collision — DONE (lenient)
`student_login()` and `parent_login()` now accept an optional `institute_id` field in
their request payload. When provided, the DB query is scoped to that institute — fixes
the collision. When omitted, old behaviour applies (first row wins), which is fine for
single-institute deployments. Non-breaking API change. Files: `schemas.py`
(`StudentLogin.institute_id`, `ParentLogin.institute_id`), `routers/auth.py` (both
login functions now build a query object and conditionally `.filter` by institute_id).
The strict version (require institute_id) was not implemented per A2.

### Pre-fix 3: pydantic exact pin — DONE
`pydantic==2.10.0` → `pydantic>=2.10.0,<3.0` in `requirements.txt`. Third time this
regression has been fixed. Root cause (likely a branch merge source) still not
identified — whoever next merges a partner branch should grep for `pydantic==` before
committing.

### Pre-fix 4: Protected wrapper role check — DONE
`main.tsx`'s generic `Protected` component now checks `getRole() === 'teacher'` in
addition to `isLoggedIn()`, matching the pattern `StudentProtected`/`ParentProtected`/
`InstituteProtected` already used. A logged-in student/parent/institute-admin no
longer loads teacher-only page shells at `/schedule`, `/students`, `/create-test`,
`/attendance`, `/payments`; they redirect to `/login` instead.

### Item 0: MCQ generation → teacher-authored questions — DONE
The `mcq_auto` test type is kept. The LLM call is gone.

**What changed:**
- `backend/app/services/mcq_gen.py` — **deleted**.
- `backend/app/routers/tests.py` — `create_mcq_test` now accepts
  `{title, duration_minutes, batch, questions: [{text, option_a, option_b, option_c, option_d, correct_option}]}`
  from the teacher directly. Server-side validates `correct_option ∈ {a,b,c,d}` and
  returns 400 on any invalid question (no silent bad data). `questions_created` in
  response (was `questions_generated`). Removed `generate_mcqs` import.
- `backend/app/schemas.py` — new `QuestionIn` schema. `TestCreateAuto` rewritten
  (dropped `topic`, `num_questions`; added `questions: List[QuestionIn]`, `batch`).
  `TestOut` dropped `topic`, gained `batch`. `TestCreateDocument` gained `batch`.
- `backend/app/models.py` — `Test.topic` and `Test.num_questions` columns removed;
  `Test.batch` (nullable) added.
- `webapp/src/api/client.ts` — new exported `QuestionIn` interface; `createMcqTest()`
  payload type updated to match; `createDocumentTest()` gains optional `batch`.
- `webapp/src/pages/CreateTest.tsx` — MCQ form is now a question-builder: add/remove
  questions, text + 4 options per question, OMR radio bubble marks correct answer.
  "MCQ (auto-generated)" tab label is now just "MCQ". Both forms have an optional
  `batch` field. Analytics panel preserved, unchanged.

### Item 0b: Remove anthropic_api_key — DONE
- `database.py` — `anthropic_api_key` field removed from `Settings`.
- `requirements.txt` — `anthropic==0.39.0` removed.
- `.env.example` — `ANTHROPIC_API_KEY` block removed.

### Item 4 partial: Test batch-scoping bug — DONE
`list_available_tests` now filters by `Test.batch IS NULL OR Test.batch == student.batch`.
Tests with `batch=NULL` remain visible to all students (institute-wide). A test with a
batch set is only shown to students whose `Student.batch` matches. Teachers can set
`batch` on both MCQ and document tests at creation time. The `Test.batch` column is
new (migration 0006).

**Migration 0006** (`0006_remove_topic_num_questions_add_batch_delete_llm_tests.py`):
- Drops `tests.topic` and `tests.num_questions`.
- Captures IDs of `mcq_auto` tests with non-null `topic` (i.e. LLM-generated), deletes
  their `Question` rows, their `TestAttempt` rows, then the `Test` rows themselves —
  per A1 (delete, not keep).
- Adds `tests.batch` (nullable).
- **Run `alembic upgrade head` before starting the backend** — without it, SQLAlchemy
  will fail on the missing/extra columns at startup.

### Verified
- `py_compile` clean on all changed/new backend Python files.
- Full `from app.main import app` smoke test with SQLite: all 51 routes registered
  correctly, no import errors.
- `tsc --noEmit -p tsconfig.json` clean — zero errors.
- `vite build` clean — 6.39kB CSS, 262.70kB JS, no build errors.

### Not done / open items for next session
- **Run `alembic upgrade head`** on the real dev DB (migration 0006 not yet applied).
- No visual QA of the new question-builder UI — `npm run dev` and check the MCQ form
  in a real browser before building more test-authoring features on top.
- Pre-fix 2's lenient fix protects single-institute deployments fully; the strict
  version (requiring `institute_id` always) and the full email-auth migration (HANDOFF
  scope-decisions item 1) are still deferred.
- `TestAnalytics` shows `attempt_count`/`average_score` correctly, but now that the
  MCQ form is the teacher-authored question-builder, the existing analytics `questions`
  list will correctly show per-question text from the teacher's own authored questions
  (not placeholder text anymore) — worth a manual check once a real test is created.
- The remaining scope-decisions items (2 OTP subsystem, 3 My Profile, 5 scheduling
  robustness/recurrence, 6 iOS) are all still open.
- The subscription/billing model - implemented in the "subscriptions + student fee payments" session at the bottom of this file.
- Manual Intervention Required items at the top of this file remain unresolved.

## Failed approaches
*(No new failed approaches this session. The only non-trivial stumble was writing
`CreateTest.tsx` via PowerShell here-strings, which mangled single-quote escaping
throughout the file and caused 100+ tsc errors. Fixed by writing via the editor tool
directly instead. The broken intermediate state was replaced before commit.)*

---

## Follow-up session: design system + nav shell

**Tasks asked for:** Implement the UI Design & Layout Spec (approved sections 1, 2, 4, 5).
Section 3 (content layout) explicitly rejected/deferred — not touched.

### What changed

#### `webapp/index.html`
- Added **Cinzel** (wght@400;700) to Google Fonts (Castellar dropped — Monotype trademark).
- Added inline `<script>` before React loads that reads `localStorage.getItem('wandor_theme')`
  and applies `data-theme="dark"` to `<html>` if set — prevents white flash on dark users.

#### `webapp/src/index.css` — full rewrite
- **New core tokens:** `--paper #eee9e0`, `--ink #141414`, `--signal-red #c1272d`,
  `--ink-blue #1f3f8f`, `--surface #f7f4ec`, `--paper-line #d8d2c4`, `--muted #6b6656`.
- **`--radius: 0`** throughout (hard edges, no soft border-radius anywhere).
- **`--accent` is now `--signal-red`** (was `--ink-blue`). Primary buttons are red.
- **Dark mode block** (`[data-theme="dark"]`): flips all palette tokens. Nav vars are
  NOT in this block — nav is always `#141414` regardless of mode.
- **Nav is now always dark.** Added `--nav-bg: #141414`, `--nav-text`, `--nav-text-active`,
  `--nav-text-hover` as separate non-flipping tokens.
- **Bottom tab bar** (`.bottom-tab-bar`): new CSS, `display: none` on desktop, `display: block`
  on `<640px`. Signal-red top border, active tab gets red `border-top` and red text.
- **Backward-compat aliases:** `--rule → --paper-line`, `--stamp-red → --signal-red`,
  `--ink-blue-deep`, `--highlight`, `--highlight-ink` kept so existing page classes still work.
- **Button hierarchy:** primary=red fill, `.btn-secondary`=ink fill (new), `.btn-ghost`=transparent,
  `.btn-danger`=red outline (fills on hover, distinct from solid primary).
- **OMR bubble** fill updated to `--signal-red` (was `--ink-blue`). Border transitions to red
  on check. Focus ring is red.
- **WCAG touch targets:** `min-height: 44px` on buttons, `52px` on bottom-tab.

#### `webapp/src/components/Layout.tsx` — full rewrite
- Removed `useNavigate` (unused after logout path changed to `window.location.href`).
- `TEACHER_LINKS` — 5 entries with explicit `end` prop. Same routes as before.
- `INSTITUTE_LINKS` (new) — 4 entries: Institute + Teachers (both `/institute` for now,
  distinct routes planned for a future session), Students + Analytics (disabled, `to: null`).
- `NavItem` union type enforces that disabled items have `to: null`, enabled items have `to: string`.
- Desktop: `<nav className="nav">` with dark bar, brand mark left, `.nav-links` centered,
  `.nav-logout` button right. Disabled tabs render as `<span className="nav-tab-disabled">`.
- Phone: same top bar shows only brand mark (wordmark hidden via CSS). Below content,
  `.bottom-tab-bar` renders role tabs. Disabled tabs rendered as non-interactive `<span>`.
- Student and Parent roles: `getLinks()` returns `[]`, so no tab bar renders at all.
  Top bar shows only brand mark + logout.

#### `webapp/src/pages/TakeTest.tsx`
- Removed all `className="page"` from outer divs — TakeTest is now truly full-bleed.
- Loading/submitted states use inline flex centering, no `.page` cap.
- MCQ variant has its own modest 720px cap inline — wider than the content-layout column
  since answer options benefit from more width during reading.

#### `webapp/src/api/client.ts`
- Added `setTheme(dark: boolean)` and `isDarkTheme(): boolean` exports.
  `setTheme` writes to `localStorage` AND sets the `data-theme` attribute live.
  Ready for the Settings page to call — no other wiring needed.

### Dark-mode toggle approach
The toggle lives in a future Settings page (not yet built). The mechanism is already
complete: `setTheme(true/false)` in client.ts + index.html flash-prevention script +
`[data-theme="dark"]` CSS block. When Settings ships, it calls `setTheme` on a toggle flip.

### Institute admin disabled tabs
Students and Analytics tabs shown greyed out (`opacity ~20%`, `cursor: not-allowed`).
Both Institute and Teachers currently point to `/institute` (one page). This is a known
limitation documented in the Layout comment — each tab gets its own route as features land.

### Verified
- `tsc --noEmit` clean.
- `vite build` clean — 8.70kB CSS (up from 6.39kB, new CSS), 263.56kB JS.

### Not done / still open after this session
- **Section 3 (content layout)** — explicitly deferred. The `.page` 640px cap is still in
  place as a stopgap. Needs a fresh proposal before implementation.
- **Ribbon component** — mentioned in spec section 4, not built. No concrete screen to attach
  it to yet. Build it when a page with a "topper" or "overdue" hero moment ships.
- Visual QA in a real browser — `npm run dev`, resize window, check: dark top bar, red underline
  on active link, phone width shows bottom tab bar not desktop links, teacher only sees 5 tabs,
  institute admin sees Institute + Teachers active + Students + Analytics greyed out.
- All previous open items from the prior session remain open.

---

## Follow-up session: Settings page + password change

**Commit:** `52efb022`
**Tasks asked for:** Settings page (dark mode toggle, profile display, change password). Teacher profile display confirmed to include name + phone via a new GET /auth/me endpoint.

### What changed

#### `backend/app/routers/auth.py`
- **New imports:** `OAuth2PasswordBearer` (for the generic bearer scheme), `_decode` and `get_current_teacher` from `auth.py`, `PasswordChange` and `TeacherProfile` from `schemas.py`, `settings` from `database`.
- **`_any_bearer`** — a generic `OAuth2PasswordBearer(auto_error=False)` used by the change-password endpoint so it accepts tokens from any role without committing to a specific `tokenUrl`.
- **`GET /auth/me`** — teacher-only (enforced by `get_current_teacher`). Returns `{ id, name, phone, institute_id }`. Students/parents/institute-admins each have their own `/me` endpoints elsewhere.
- **`POST /auth/change-password`** — role-agnostic. Decodes the JWT directly via `_decode` to get `(sub, role)`, then looks up the right DB model (`Teacher`/`Student`/`Institute`). Verifies `old_password`, hashes and saves `new_password`. Returns `{"ok": true}`. Parent tokens get a 403 (parents have no self-managed password — PIN is teacher-set).

#### `backend/app/schemas.py`
- **`TeacherProfile`** — response model for `GET /auth/me`: `id`, `name`, `phone`, `institute_id`.
- **`PasswordChange`** — request body for `POST /auth/change-password`: `old_password`, `new_password`. `model_post_init` validator rejects `new_password` shorter than 8 chars at the Pydantic layer (before the handler runs).

#### `webapp/src/api/client.ts`
- **`getMyProfile()`** — `GET /auth/me`, teacher-only. Returns `{ id, name, phone, institute_id }`.
- **`changePassword(old, new)`** — `POST /auth/change-password`. Void return; throws on error (caller catches and surfaces the `detail` string).

#### `webapp/src/pages/Settings.tsx` — NEW
Three sections, all behind `<Layout>` (so the dark nav bar and gear button are present):
1. **Appearance** — checkbox styled as a pill toggle. `checked` reads `isDarkTheme()`. `onChange` calls `setTheme(next)` and syncs local `dark` state. The CSS transition on the checkbox background (paper-line → signal-red) is handled entirely inline.
2. **Profile** — teacher: fetches `getMyProfile()` on mount, shows name + phone in read-only fields. Student: "coming soon" placeholder. Institute admin: links to `/institute`. Parent: "linked to child's record" message.
3. **Change password** — hidden for parent role. Three inputs (current / new / confirm). Client validates: new ≥ 8 chars, new === confirm. On submit calls `changePassword()`. Success: clears form + shows "✓ Password changed." error: surfaces backend `detail` string.

#### `webapp/src/components/Layout.tsx`
- Added `useNavigate` to the import (was removed last session — needed for future use; harmless now).
- Added `<NavLink to="/settings" className="nav-logout" title="Settings">⚙</NavLink>` left of the logout button. Uses the same `.nav-logout` style so it sits quietly in the dark bar.

#### `webapp/src/main.tsx`
- Added `import Settings from './pages/Settings'`.
- Added **`LoggedInOnly`** guard: redirects to `/` if `!isLoggedIn()`, passes through for any role.
- Added `<Route path="/settings" element={<LoggedInOnly><Settings /></LoggedInOnly>} />`.

### Verified
- `py_compile` clean on `auth.py` and `schemas.py`.
- Backend smoke test: `/auth/me` and `/auth/change-password` both appear in route list (53 routes total).
- `tsc --noEmit` clean.
- `vite build` clean — 107 modules, 267.97kB JS.

### NOT tested (untested changes — verify manually before relying on)
- **Dark mode toggle visual** — the checkbox pill toggle uses `appearance: none` + inline styles. It renders correctly in modern browsers but has not been visually confirmed. Check: does the pill slide and colour change on toggle? Does the page actually go dark?
- **`GET /auth/me` against real Postgres** — smoke test only confirmed the route registers. Not tested with a live DB or a real teacher JWT.
- **`POST /auth/change-password` against real Postgres** — same. Confirmed route registers; end-to-end (wrong password rejection, correct password acceptance, hash update persisted) not tested live.
- **Settings page for non-teacher roles** — the student/parent/institute_admin branches in the Profile section are placeholders. They render but haven't been logged in as those roles and verified.
- **Gear button on phone** — `⚙` appears in the top strip (always visible). Haven't confirmed it doesn't overflow or crowd the brand mark on small screens.

### Still open
- All items from the design system session remain open.
- My Profile screen with photo upload and completion progress bar (deferred — needs storage design).
- Content layout (section 3) — still rejected/pending rework.


## Follow-up session: subscriptions + student fee payments

Two separate money flows, deliberately kept apart:
1. **SaaS subscription** - institutes and independent teachers pay the platform (Razorpay Subscriptions).
2. **Student fees** - students pay their own institute/teacher (Razorpay Orders + Route transfers).

### Subscription model (backend/app)
- `plans.py` is the ONLY place limits/features/prices live. Tiers: free (25 students, 1 teacher, no online fee collection), basic, pro (unlimited students). **Prices are placeholders** and only affect what the UI displays - the charge amount comes from the Razorpay Plan.
- `Subscription` table: exactly one owner - `institute_id` OR `teacher_id` (CHECK constraint + unique per owner). An institute-affiliated teacher is never their own payer. No row = Free.
- `services/subscriptions.py::effective_plan()` decides entitlement in one place: trialing/active/past_due/cancelled rules + `BILLING_GRACE_DAYS`. Never read `Subscription.plan` directly for gating.
- Limits only block ADDING (students via POST /students, bulk import [skips + reports rows over cap], POST /institute/students, POST /institute/teachers, join-institute). Over-limit existing data is never touched. Plan-limit errors are HTTP 402 with a plain-string `detail`, so every existing page already displays them.
- New signups get a `TRIAL_DAYS` (14) Pro trial at OTP verification (`start_trial`). Existing accounts have no row -> Free (grandfathered, nothing removed).
- `routers/billing.py`: GET /billing/plans (public), /billing/me, POST /billing/subscribe | verify | cancel | change-plan. Only an independent teacher or institute admin can manage; an institute's teachers see the plan read-only (`get_billing_actor` in auth.py).
- Cancel = at cycle end. Change-plan = at next renewal only (no mid-period proration/upgrade-now yet).
- Subscribing during a trial (or after cancelling paid time) sets `start_at` so nobody is charged for time they already have.
- Ownership of a Razorpay subscription comes from the `notes` we attach at creation, never from client input; /billing/verify also checks the signature AND that the notes match the caller.

### Student fees (routers/payments.py, rewritten)
- Before this session NOTHING created a FeeRecord and students had no fee UI. Now: POST /payments/fees (whole batch or specific students), GET /payments/records (with student names), POST /payments/fees/{id}/mark-paid (cash/UPI), DELETE (unpaid only), GET /payments/payout-status; student side: GET /payments/my-fees, POST /payments/create-order, POST /payments/verify.
- Money routing: `create-order` adds a Route `transfers` entry to the owner's linked account (`Institute.razorpay_account_id`, or `Teacher.razorpay_account_id` for independent teachers), minus `FEE_PLATFORM_COMMISSION_BPS`. **Fee money is never routed to the platform account** - with no linked account (or a plan without `online_fee_collection`) online payment is refused with 409 and the student sees "pay your teacher directly".
- Linking an account is an operator action: `python -m scripts.set_payout_account --institute-phone ... --account-id acc_...` (verifies the account with Razorpay first). Not self-serve on purpose - whoever can set it controls where fee money goes.
- Open orders are reused instead of minting a new order per tap.
- ONE webhook (`POST /payments/webhook`) handles both `subscription.*` and `payment.captured`/`order.paid`. Signature-verified; **refuses (503) if RAZORPAY_WEBHOOK_SECRET is empty** (an empty HMAC key is forgeable); `webhook_events` table makes redelivery idempotent. Subscription events re-fetch the current state from Razorpay rather than trusting the payload snapshot.

### Migration / env / packages
- Migrations `0013` (subscriptions, webhook_events, `razorpay_account_id` on institutes+teachers, fee_records.description/payment_mode/created_at) and `0014` (fee_records.duplicate_payment_id). Verified on a real PostgreSQL 16: up -> down -> up, `alembic check` reports zero drift vs models.py, and the one-owner CHECK constraint is enforced. NOT yet run on your production DB. **See the warning below about the older migration chain.**
- New env: RAZORPAY_PLAN_{BASIC,PRO}_{MONTHLY,YEARLY}, TRIAL_DAYS, BILLING_GRACE_DAYS, FEE_PLATFORM_COMMISSION_BPS (see .env.example).
- requirements.txt: added `setuptools<81` (razorpay 1.4.2 imports pkg_resources).

### Frontend (webapp/src)
- New `pages/Billing.tsx` at /billing (teacher + institute_admin; linked from Settings and the institute dashboard). New `lib/razorpay.ts` Checkout helper.
- `Payments.tsx` rewritten: add fees to a batch/student, names instead of UUIDs, paid/unpaid filter, mark paid, delete, payout-status banner. `StudentHome.tsx` gained a Fees section with Pay now.

### To go live (checklist)
1. Razorpay dashboard: create 4 Plans (amount/period matching plans.py), paste the plan_ ids into env; blank = not purchasable.
2. Razorpay dashboard: webhook -> `<backend>/payments/webhook`, events: payment.captured, order.paid, **refund.processed** (added in Phase 3 - without it refunds never update the app), subscription.activated/charged/pending/halted/cancelled/completed. Set RAZORPAY_WEBHOOK_SECRET.
3. Enable **Route** on the Razorpay account, then create + KYC each institute's/teacher's linked account and run set_payout_account.
4. `alembic upgrade head` on production.
5. Decide real prices/limits in plans.py.
6. **(added Phase 3)** Meta Business Manager: create + get approved the WhatsApp templates `fee_created` (4 variables) and `payment_receipt` (4 variables) - exact variables in the Phase 3 entry. Until approved, fee/receipt notices fall back to SMS (costs money).
7. **(added Phase 1)** Set `FEE_PLATFORM_COMMISSION_BPS` (0 = every online fee payment costs you Razorpay's fee; a startup warning logs this). Rate limits: `RATE_LIMIT_*` in `.env.example`.
8. `alembic upgrade head` now also applies `0015` (fee payment ledger + backfill) - see Phase 3.

### Verification actually done
- `python -m tests.test_billing_flow` - 13 end-to-end tests with a FAKE Razorpay client, passing on both SQLite and PostgreSQL 16 (`TEST_DATABASE_URL=postgresql+psycopg://... python -m tests.test_billing_flow`). Covers trial, caps, subscribe/verify/webhook/idempotency, cancel, change-plan, fee routing payload, cross-tenant access, odd webhooks. Deliberate mutations (remove student cap, wrong payout account, grant access on pending) each made the suite fail, and the 4 review-round gaps below each FAILED before their fix.
- Frontend: `tsc --noEmit` clean, `vite build` succeeds.
- **NOT verified**: any call to the real Razorpay API (Subscriptions, Route transfers, `subscription.edit` with `schedule_change_at`), the Checkout popup, or a real webhook. First test-mode run against real Razorpay keys is the next step.

### Still open / known gaps
- Route onboarding is manual (no self-serve KYC flow / bank-detail capture).
- No proration or "upgrade now"; no invoice list; no GST invoices for subscription charges. **[STILL OPEN - billing Phase 4]**
- No platform-admin panel (payout accounts, comps/overrides are CLI/DB only).
- A teacher who joins an institute must cancel their personal subscription first (enforced), but their old Subscription row is left in place.
- Partial fee payments aren't supported (a fee is paid in full or not at all). **[DONE in billing Phase 3]**


### Review round 2 (gap audit) - found, reproduced with a failing test, then fixed
1. **Double subscription during a trial.** Subscribing mid-trial defers the first charge (Razorpay status `authenticated`), which was not recorded, so the UI showed nothing and the customer could subscribe again = two live subscriptions. Now the pending subscription is linked (shown as "starts after trial", cancellable, a second subscribe is a 409).
2. **Old subscription kept charging.** When a new subscription activated over an old one, the old Razorpay subscription was never cancelled. Now cancelled best-effort after commit (`cancel_superseded`; failure logs `SUPERSEDED_SUBSCRIPTION_NOT_CANCELLED` - cancel it in the Razorpay dashboard).
3. **Failed-payment dead end.** A halted (past_due) subscription blocked re-subscribing and the UI offered nothing. Now allowed ("Start new subscription"); cancelling a past_due/pending subscription cancels immediately.
4. **Orphaned fee payments.** Two open orders for one fee (double-tap / two devices) left the earlier order's payment unmatched. Webhook + verify now fall back to the order's `receipt` (= fee id), guarded so a non-UUID receipt can't crash Postgres.
5. **Silent double payment.** Cash recorded while the student's online order was still open -> second payment ignored. Now stored in `fee_records.duplicate_payment_id`, logged as `DUPLICATE_FEE_PAYMENT`, and shown to the teacher as "Paid twice - refund needed" (**Phase 3: now "Overpaid - refund needed", covers any money beyond what is owed, and clears itself when the refund completes**).
6. Billing UI no longer claims "You're on Pro" when Razorpay hasn't confirmed the charge yet (UPI lag).

### WARNING: the older migration chain does not run on an empty PostgreSQL
`alembic upgrade head` from scratch fails at 0001 (enum `classstatus` created twice; needs `create_type=False`) and again at 0005 (UUID/String foreign-key mismatch), and there are probably more. It only "works" on SQLite. Production must have been created some other way (`create_all` + stamp?). I did not repair history. Do NOT rely on a from-scratch `alembic upgrade head` on a new Postgres until that is fixed; for an existing DB at 0012, `alembic upgrade head` applies 0013+0014 (verified above).

### Decisions still yours (business/planning, not code bugs)
- **Gateway cost on fee payments.** Razorpay's fee on each student fee payment is charged to the PLATFORM, and with `FEE_PLATFORM_COMMISSION_BPS=0` the institute gets 100% - so every fee payment costs you money. Set a commission (or pass the fee on) before enabling online fees. Refunds also come out of the platform's Razorpay balance unless refunded with `reverse_all`.
- **GST.** Subscription prices should be GST-inclusive or GST added on top; decide, and issue invoices. Note UPI Autopay debits above Rs 15,000 need the customer's PIN each time (Razorpay docs), so a GST-inclusive yearly price over that will see more failed renewals; the Pro yearly placeholder (Rs 14,990) sits just under it.
- **[DONE in billing Phase 2]** **Parents can't pay.** The parent portal shows fees but has no Pay button, and for minors the parent is usually the payer. Adding it = reuse create-order/verify behind `get_current_parent`. Recommended next.
- **[DONE in billing Phase 3: refund webhook, receipts, fee-created notice, partial payments. Refunds are still ISSUED from the Razorpay dashboard.]** **Refund handling is manual** (no refund webhooks / status reversal), and there are no fee receipts, no notification when a fee is created, no partial payments.
- **[DONE in billing Phase 1]** **Free plan still sends fee-reminder WhatsApps** (each costs money) - gate it if that matters.
- **[DONE in billing Phase 1 for create-order, subscribe, change-plan; verify endpoints and the rest of the app are still unlimited]** No rate limiting on create-order / subscribe (project-wide gap, not specific to billing).
- Deleting an unpaid fee while a student's order is open would orphan that payment (logged as `ORPHAN_FEE_PAYMENT`).


---

## Follow-up session: billing Phase 1 - harden what exists

**Plan:** billing work is split into 5 phases (1 harden, 2 parent pays, 3 fee lifecycle,
4 subscription completeness, 5 go live). This entry is Phase 1. Each phase ends with tests,
`tsc`, `vite build` and a HANDOFF entry.

**Asked for:** rate limit `create-order` and `subscribe`; gate fee-reminder WhatsApps on Free;
decide the platform commission.

### 1. Rate limiting - DONE
- New `app/ratelimit.py`: sliding-window limiter, keyed by the caller's **verified JWT subject**
  (falls back to client IP only when there is no valid token). Per person, so a whole coaching
  centre behind one IP is never throttled together. Over limit -> HTTP 429, `Retry-After` header,
  plain-string `detail` (existing pages already render it).
- Applied to: `POST /payments/create-order` (10/min per student), `POST /billing/subscribe` and
  `POST /billing/change-plan` (5/min per account, separate bucket each). `change-plan` was added
  beyond the ask because it also calls Razorpay.
- Settings (`database.py`, `.env.example`): `RATE_LIMIT_ENABLED` kill switch,
  `RATE_LIMIT_PAYMENT_PER_MIN`, `RATE_LIMIT_BILLING_PER_MIN`. `0` = unlimited for that bucket.
- **Limitation:** counters live in process memory. N workers/instances = up to N x the limit.
  Fine on one instance; move to Redis before scaling out. Memory is bounded (stale keys purged
  past 20k keys).
- Not covered: `/billing/verify` and `/payments/verify` (signature-checked, no Razorpay create
  call), and every non-billing endpoint (login, OTP) - project-wide rate limiting is still open.

### 2. Free-plan fee reminders gated - DONE
- `plans.py`: new feature flag `fee_reminders` (Free = False, Basic/Pro = True; trial = Pro so
  trialing owners get them). Exposed as `fee_reminders` on `GET /billing/plans` and
  `GET /billing/me`.
- `services/fee_reminders.py`: per fee, resolve the owner and check the flag (one lookup per
  owner per pass). Skipped fees are NOT touched (`last_reminder_sent_at` unchanged), so they
  resume the day the owner upgrades. Summary gained `skipped_plan`. A student with no owner
  is treated as not entitled.
- `POST /payments/send-reminders-now`: Free owner now gets HTTP 402 with a plain message
  instead of a silent "sent 0". The daily cron just skips them.
- Frontend: `Payments.tsx` shows the 402/429 message next to the button (the old handler had
  no catch, so an error would have shown nothing) plus a "skipped" count; `Billing.tsx` shows
  "Fee reminders on/off" and per-plan reminder line; `client.ts` types updated.
- Behaviour change to know about: existing Free-plan users stop receiving reminders on deploy.

### 3. Commission - NOT DECIDED, left at 0
- You did not give a number, so `FEE_PLATFORM_COMMISSION_BPS` stays 0. Razorpay's fee on every
  online fee payment is charged to the platform, so at 0 each online payment costs money.
- Added: a startup WARNING log when a Razorpay key is set and commission is 0, and a comment
  in `.env.example`. Verified it fires at 0 and stays silent at 200.
- **Open decision:** pick a value covering Razorpay's fee + GST on that fee before enabling
  online fees for real institutes. Code already clamps to 0-5000 bps.

### Verified
- `python -m tests.test_billing_flow`: 19 pass (13 old + 6 new, SQLite, fake Razorpay).
  New: create-order limit (per-user, kill switch, 0 = unlimited), blocked call makes no
  Razorpay request, subscribe/change-plan limits with separate buckets, forged tokens don't
  get private buckets, Free skipped then reminded after upgrade + dedupe + trial + institute
  mix, plan catalog exposes the flag.
- Mutation-checked: removing the limiter from create-order, removing it from subscribe,
  removing the reminder gate, removing the manual-endpoint 402 each made the suite fail.
- `tsc --noEmit` clean, `vite build` clean. `py_compile` clean on all edited backend files.
- No migration needed (no schema change).
- **NOT verified:** Postgres run of the new tests (only SQLite this session), real
  WhatsApp/Razorpay, or the UI in a browser.

### Still open after Phase 1
Phases 2-5 and the commission decision. (Phase 2 is the next entry below.)


---

## Follow-up session: billing Phase 2 - parents can pay

**Asked for:** let a parent pay their child's fees from the parent portal (the biggest gap in
the original handoff: a parent was the likeliest payer but had no Pay button).

### What was built - DONE
- **No duplicated payment logic.** `routers/payments.py` now has three shared helpers that
  take the `Student` the caller is scoped to: `my_fees_for`, `create_order_for`,
  `verify_payment_for`. The student routes (`/payments/my-fees`, `/create-order`, `/verify`)
  are thin wrappers over them - behaviour unchanged (all 19 earlier tests still passed right
  after the refactor, before any parent code existed).
- **New parent routes** in `routers/parents.py`, parent token only:
  - `GET  /parents/my-fees` - fees (with description/paid-on) + `online_payment_available`
  - `POST /parents/create-order` - own rate-limit bucket `parent-create-order`, same
    `RATE_LIMIT_PAYMENT_PER_MIN` setting
  - `POST /parents/verify`
  - The old `GET /parents/fees` is kept untouched for compatibility; the dashboard no longer
    uses it.
- **Who can touch what:** a parent token resolves (via `get_current_parent`) to exactly one
  child, so only that child's fees are reachable. A student/teacher/no token on parent routes
  -> 401; a parent token on the student's `/payments/*` routes -> 401.
- Money flow is identical to a student paying: Route transfer to the institute/teacher's linked
  account minus commission, same idempotent mark-paid, same webhook, same duplicate-payment
  flag. Parent and child tapping Pay on the same fee reuse the one open order.
- **Frontend:** new shared `components/PayableFees.tsx` (fee cards + Checkout flow) used by BOTH
  `StudentHome.tsx` and `ParentDashboard.tsx`. Parent Checkout description is prefixed with the
  child's name. `client.ts`: `getChildFeesPayable`, `createParentPaymentOrder`,
  `verifyParentFeePayment`.
- UI changes you will notice: the parent fee list is now cards (same as the student's), not a
  table, so the separate "Amount paid" column is gone; offline hint reads "Pay the teacher
  directly" (was "Pay your teacher directly" on the student page).

### Verified
- `python -m tests.test_billing_flow`: **25 pass** (19 + 6 new, SQLite, fake Razorpay). New:
  full parent pay flow incl. webhook-after and no duplicate flag; cross-family isolation (can't
  create an order for or verify a payment against another child's fee, even a validly signed
  one); wrong-role matrix; Free plan / no payout account -> 409 and `online_payment_available`
  false; separate rate-limit bucket; legacy `/parents/fees` still works.
- Mutation-checked: removing the ownership check in verify, dropping the student filter in
  create_order_for, removing the parent rate limit, and swapping parent auth for student auth
  each made the suite fail.
- `tsc --noEmit` clean, `vite build` clean. No migration (no schema change).
- **NOT verified:** UI in a browser; a real Razorpay Checkout opened from the parent page;
  Postgres run of the new tests.

### Known limits / left for later
- No record of WHO paid (parent vs student) - `payment_mode` is just "online". Phase 3 receipts
  would be the place to add it if wanted.
- Parent still cannot see receipts, or pay part of a fee (Phase 3).
- The parent's phone is not prefilled in Checkout (kept identical to the student flow rather
  than add an unverified Razorpay field).

### Still open after Phase 2
Phases 3-5 and the commission decision. (Phase 3 is the next entry below.)


---

## Follow-up session: billing Phase 3 - fee lifecycle

**Asked for:** fee-created notice, receipts, refund webhooks, partial payments (all four in
one phase; partial payments was the big one).

### The foundation: a payment ledger - DONE
- New table `fee_payments` (model `FeePayment`): one row per payment or payment attempt.
  `status` pending|paid, `amount_paise` and `refunded_paise` (integers, exact), `mode`
  online|manual, Razorpay order/payment ids, `paid_by` student|parent|teacher.
- `FeeRecord.amount_paid / is_paid / paid_at` are now a **cache** of the ledger. The ONLY code
  allowed to change them is `services/fee_ledger.py` (`capture`, `record_manual`,
  `apply_refund`, `recompute`). Do not set them by hand anywhere else.
- Every Razorpay order we create now gets a `pending` ledger row, so the amount and who opened
  it are known when the payment lands. `_payment_for_order` finds it (row locked on Postgres);
  orders with no row (made before this deploy) fall back to the order's `receipt` = fee id.
- Overpayment is never swallowed: if net received exceeds what is owed (stale order paid,
  online payment after cash, etc.) `duplicate_payment_id` is set; it **clears itself** when
  refunds bring the net back down. UI label is now "Overpaid - refund needed".
- **Migration `0015`** adds the table and `fee_records.allow_partial` (default false) and
  backfills one `paid` ledger row per fee that has money on it. A fee already flagged duplicate
  keeps the flag but gets no ledger row (the extra amount was never recorded); a refund of that
  payment still clears the flag.

### 1. Partial payments - DONE
- Teacher sets "Let them pay in instalments online" per fee (`allow_partial`). Default is
  pay-in-full, exactly as before.
- `POST /payments/create-order` and `/parents/create-order` take optional `amount`. Rules: only
  if `allow_partial`; <= balance; >= Rs.1; and the leftover must be 0 or >= Rs.1 (Razorpay's
  minimum, so no unpayable crumbs). Open orders are reused only for the same amount. The Route
  transfer and commission are computed per instalment.
- Teacher can ALWAYS record a part-payment by hand: `POST /payments/fees/{id}/mark-paid` takes
  optional `{amount}` (no body = whole balance, unchanged).
- Fees with money received can't be deleted (400). Abandoned checkout rows go with the fee.
- Reminders keep working: a part-paid fee is still unpaid, reminded for the remaining amount.

### 2. Receipts - DONE
- `GET /payments/receipts/{id}` (teacher, own students), `/payments/my-receipts/{id}` (student),
  `/parents/receipts/{id}` (parent's child). 404 for anyone else and for unpaid attempts.
- Receipt number is derived from the payment id (`R-` + 10 chars), nothing extra stored.
  New printable page `/receipt/:paymentId` (print / save as PDF). Receipt links appear on the
  student, parent and teacher fee lists. Fee lists now show each payment, who paid
  (`paid_by` = whoever completed Checkout, not whoever opened the order), and refunds.

### 3. Refund webhook - DONE
- Handles `refund.processed`. Takes the payment's **cumulative** `amount_refunded` from Razorpay
  (`payment.fetch`) rather than adding the event amount, so replays and multiple partial
  refunds converge. If Razorpay can't be reached it answers **503** (nothing committed, so
  Razorpay retries). Refund total is clamped to the payment amount.
- A refund puts the fee back to unpaid if it drops below what is owed (`paid_at` cleared,
  reminders resume, payer can pay again). Refunds are still ISSUED from the Razorpay dashboard;
  there is no refund button in the app.
- **You must add `refund.processed` to the events ticked on the Razorpay webhook.**

### 4. Fee-created notice + receipts by message - DONE (gated, unverified live)
- `services/fee_notices.py`: "new fee" notice on fee creation, receipt message on every received
  payment (online or recorded by hand), to student and parent. Runs as FastAPI background tasks
  after the response and commit, in its own DB session: a failing provider can never fail or slow
  a payment (tested). Receipts are sent once per payment even though verify and webhook both
  report it.
- Paid plans only, same `fee_reminders` flag as Phase 1 (label now "reminders & notices").
  **Free users get none.**
- `notify()` gained `template_params` (fills WhatsApp template body variables).
- **ACTION REQUIRED in Meta Business Manager** - create and get approved, with exactly these
  body variables, or WhatsApp rejects the message and it falls back to **SMS (costs money)**:
  - `fee_created`: {{1}} student {{2}} amount {{3}} due date {{4}} description or "-"
  - `payment_receipt`: {{1}} student {{2}} amount {{3}} receipt no {{4}} balance note

### Verified
- `python -m tests.test_billing_flow`: **36 pass** (25 old + 11 new). New cover: student then
  parent part-paying one fee, part-payment rules, manual part-payments + delete rules,
  abandoned orders, stale-order overpayment + flag clearing, refund idempotency/partial/full,
  refund edge cases (unknown payment, Razorpay down -> 503 then retry works, clamp, legacy flag),
  receipt content + isolation across student/parent/teacher, notices (Free silent, paid plan
  student+parent, exactly once, failing provider harmless), `paid_by`, and a messy mixed sequence
  where the cached totals are checked against the ledger after every step.
- `python -m tests.test_migration_0015` (SQLite): schema, backfill of online/manual/no-mode/
  duplicate fees, ledger == cached totals, downgrade, re-upgrade.
- Mutation-checked (each break made a test fail): capture idempotency, refunds in net, refund
  clamp, flag clearing, partial rule, leftover-under-Rs.1 rule, receipt scoping, delete-with-
  payments, refund 503, notice plan gate, verify ownership, `paid_by`; and in the migration
  the unpaid-fee filter, online/manual detection, paise conversion.
- `tsc --noEmit` clean, `vite build` clean.
- **NOT verified:** a real Razorpay order/refund; real WhatsApp/SMS; Postgres (the migration and
  `with_for_update` were only run on SQLite); the UI in a browser (Pay with amount box, receipt
  page, teacher "Record payment" prompt).

### Known limits / watch for
- Existing daily overdue reminder sends template `fee_reminder` with NO variables, so WhatsApp
  users see only that template's fixed text; amounts appear only in the SMS fallback. Not
  changed here.
- `/payments/verify` and `/parents/verify` still have no rate limit (Phase 1 note).
- Two payers racing partial orders can overpay; that is flagged, not prevented.
- Pending (abandoned) ledger rows accumulate; harmless, could be pruned later.
- Teacher "Record payment" uses a browser prompt box - functional, not pretty.

### Still open (next: Phase 4 - subscription completeness)
Upgrade-now/proration, invoice list, GST decision (inclusive vs on top). Then Phase 5 go-live
(migration chain on empty Postgres, real Razorpay test-mode run, checklist), plus the commission
decision from Phase 1.


---

## Follow-up session: billing Phase 4.0 - cheap fixes before Phase 4 proper

Phase 4 (subscription completeness) is being delivered in parts so a session that runs out of
budget still leaves a consistent repo + HANDOFF. Plan: **4.0** cheap fixes (this entry) -> **4.1**
GST + invoice table/migration -> **4.2** invoice list API (from `subscription.charged` webhook)
-> **4.3** upgrade-now with proration (backend) -> **4.4** Billing UI (invoices, upgrade-now,
"+ GST" copy). Each part ends with tests and its own entry here.

### Owner decisions recorded (from the planning chat; confirm if either has changed)
- **GST is added on top**: price shown as "Rs X + 18% GST". Store base, GST and total as separate
  columns on each invoice; proration runs on the BASE, GST is computed after.
- **Commission stays 0 for v1.** Razorpay's fee on each Route fee payment then comes out of the
  platform's side. Check the real deduction in the Phase 5 test-mode run before launch; a small
  `FEE_PLATFORM_COMMISSION_BPS` (e.g. 50) is the lever if it hurts.
- "Free plan" for reminder gating means trial expired / no paid plan (gating already goes through
  `effective_plan()`/`has_feature`, never a plan name).

### What changed
1. **Rate limit on the three verify endpoints** (`POST /payments/verify`, `POST /parents/verify`,
   `POST /billing/verify`). New setting `RATE_LIMIT_VERIFY_PER_MIN` (default 20, 0 = unlimited,
   covered by the existing `RATE_LIMIT_ENABLED` kill switch). Each endpoint has its own bucket, keyed
   by user id. Blocked calls never reach Razorpay. NOTE: the limiter falls back to
   `request.client.host` only for unauthenticated calls; these endpoints are all authenticated so
   Render's proxy IP is not an issue here, but it WILL be for login/OTP limiting (not done yet) -
   run uvicorn with `--proxy-headers --forwarded-allow-ips='*'` (or equivalent) when that is added.
2. **Overdue reminder amount** (`services/fee_reminders.py::reminder_template`). The old
   `fee_reminder` template has no variables, so WhatsApp users never saw the amount (SMS did). Now
   two settings: `FEE_REMINDER_TEMPLATE` (default `fee_reminder`) and `FEE_REMINDER_TEMPLATE_VARS`
   (default `false`). Default behaviour is unchanged on purpose - Meta rejects variables sent to a
   template that has none. **To actually fix it:** create+approve a Meta template (suggested
   `fee_reminder_v2`) with 4 body variables `{{1}} student {{2}} amount owed {{3}} due date
   {{4}} "was due"/"is due"`, then set `FEE_REMINDER_TEMPLATE=fee_reminder_v2` and
   `FEE_REMINDER_TEMPLATE_VARS=true`.
3. README: parent-login line was stale, fixed. (The other HANDOFF/README staleness reported earlier
   - `refund.processed` in the checklist, partial payments, "Overpaid", billing section - was already
   corrected in the Phase 3 files; re-checked.)

### Verified
- `python -m tests.test_billing_flow`: 38 pass on SQLite (36 before + 2 new). The older reminder
  test's notify stub was widened to accept the new `params` argument.
- Mutation checks, each restored and diffed afterwards: removing the parent-verify limit fails
  `test_verify_endpoints_are_rate_limited_...`; always sending template variables fails
  `test_overdue_reminder_whatsapp_variables_only_when_template_has_them`.
- NOT verified: a real WhatsApp send of the v2 template (needs Meta approval), Postgres run.

### Heads-up found while reading Razorpay docs (affects 4.3 and the EXISTING change-plan)
Razorpay's "Update a Subscription" API errors with "Subscriptions cannot be updated when payment
mode is UPI". `POST /billing/change-plan` calls `subscription.edit(...)`, so for customers who
authorised UPI Autopay it will currently return 502. Phase 4.3 must not depend on `subscription.edit`
succeeding; Phase 5's test-mode run must try change-plan with a UPI-authorised subscription.

### Stale copy in the zip
`wandor/wandor/` inside the uploaded zip is an OLDER duplicate of the whole repo (937-line HANDOFF).
It was not touched. Work happens in the outer `wandor/`; delete the inner copy when convenient.

---

## Follow-up session: billing Phase 4.1 - GST + invoice table, migration 0016, numbering

Foundations for invoices. **Nothing calls the new code yet** - no endpoint creates or lists invoices;
Phase 4.2 wires `issue_invoice()` to the `subscription.charged` webhook and adds the list API.
Owner decision applied: **GST is added on top** (18%), base/GST/total stored separately.

### What changed
1. **`services/invoices.py` (new)** - all the money rules in one place:
   - `gst_on_top(base)` -> (gst, total); `split_inclusive(total)` -> (base, gst); `price_breakdown(plan, cycle)`.
     Integer paise only. Rounding is half-up on the GST amount, so base + GST == total exactly. Backing GST
     out of a total returns the original base for every whole-paisa amount (checked for 0, 5, 12, 18, 28%).
   - `financial_year_label()` - April-March decided in **IST** (18:30 UTC on 31 Mar is already 1 Apr).
   - `next_invoice_number()` - `WND/2627/000001` (prefix/FY/6-digit seq, <= 16 chars as GST rules require).
     One row-locked counter per financial year; consecutive, restarts each FY, and a rolled-back issue gives
     its number back (number + invoice insert share one savepoint).
   - `issue_invoice(db, sub, plan=, cycle=, total_paise= | base_paise=, razorpay_payment_id=...)` - idempotent
     on `razorpay_payment_id` (webhook redelivery / webhook-vs-verify race returns the existing invoice, burns
     no number). **Pass `total_paise=` for a real Razorpay charge** (the invoice then matches the money that moved,
     even if prices or the rate change later). Pass `base_paise=` only for amounts WE compute (4.3 proration:
     proration on the BASE, GST after). Flushes, does not commit - the caller commits.
2. **`models.py`: `Invoice`, `InvoiceCounter`.** DB-level CHECKs: `total = base + gst`, amounts >= 0; UNIQUE
   `invoice_number` and `razorpay_payment_id`. Each invoice snapshots `gst_rate_bps`. `kind` (default
   `subscription`) lets 4.3 add `proration` invoices without a schema change. Invoices are append-only.
3. **Migration `0016_invoices_and_gst.py`** - two new tables, nothing altered, nothing backfilled. Charges made
   before this migration have **no invoice**.
4. **Plan catalog (`GET /billing/plans`)**: existing `price_monthly` / `price_yearly` are unchanged and are now
   documented as BASE rupees excluding GST. New fields: `gst_rate_percent`, `gst_monthly_paise`,
   `total_monthly_paise`, `gst_yearly_paise`, `total_yearly_paise`. Frontend untouched (new fields are additive;
   `Billing.tsx` still shows the base price with no "+ GST" - that copy is Phase 4.4).
5. **Settings**: `GST_RATE_BPS` (default 1800), `INVOICE_PREFIX` (default `WND`) in `database.py` + `.env.example`.
6. Tests: `test_migration_0015.py` now also drops the 0016 tables before replaying (the models include them) and
   no longer pins head to 0015. README: test list + GST pricing note.

### !! Razorpay Plans must now be created at base + GST
The charge amount comes from the Razorpay Plan, not from `plans.py`. With GST on top, the placeholder prices mean:
Basic Rs 588.82/mo (58882 paise), Rs 5,888.20/yr; Pro Rs 1,768.82/mo, Rs 17,688.20/yr. Use the `total_*_paise`
values from `GET /billing/plans` when creating the 4 Plans. **Pro yearly (Rs 17,688.20) is above Rs 15,000**, the
UPI Autopay no-PIN limit noted in section A - decide: lower the Pro yearly base to <= Rs 12,711 (so total <= Rs 15,000),
or accept a PIN on each yearly debit. Not changed, prices are placeholders.

### Verified
- `python -m tests.test_billing_flow`: **49 pass on SQLite** (38 before + 11 new). `python -m tests.test_migration_0015`
  and `python -m tests.test_migration_0016`: pass.
- **PostgreSQL 16.2** (real server): all 11 new tests pass, including a real-thread test
  (`test_concurrent_issuers_get_gap_free_unique_numbers_postgres_only`): 8 simultaneous issuers on a brand-new
  financial year get exactly 1..8, and 6 racing on the same payment produce one invoice and use one number.
  Migration 0016 up -> down -> up on Postgres, `alembic check` = "No new upgrade operations detected".
  Skipped automatically on SQLite. Run: `TEST_DATABASE_URL=postgresql+psycopg://... python -m tests.test_billing_flow`.
- Mutation checks (one guard broken at a time, originals restored and diffed): round-down GST, round-down split,
  ignoring IST, one global counter, re-raising on a lost race, no savepoint (number leaks), accepting a >16-char
  number, dropping the total CHECK, dropping UNIQUE on payment id - each made a test fail.
- NOT verified: `tsc` / `vite build` (frontend untouched), anything against real Razorpay.

### Found while running the suite on PostgreSQL (PRE-EXISTING, not caused by 4.1)
The untouched Phase 4.0 code fails **2 tests on Postgres** and passes them on SQLite:
`test_parent_cannot_touch_another_childs_fee` and `test_receipts_content_and_isolation`. Both send a malformed id
(`"nope"`) where a UUID is expected; SQLite just finds no row (404) but Postgres raises `DataError`, so the app
returns **500 instead of 404** for a malformed fee/payment id (seen on `POST /parents/create-order` and the receipt
route; other id-taking routes likely behave the same). Harmless to data, but fix it in Phase 5 (validate the id as a
UUID before querying, or catch `DataError` -> 404) and re-run the suite on Postgres. Everything else passes there.

### Stale copy in the zip (update)
The `wandor-phase3.zip` handed over contained a nested `wandor/wandor/` (an older duplicate repo, 83 files). The
`wandor-phase4_0.zip` did not. The 4.1 zip does not contain it either. If you ever see it again, delete it.

---

## Follow-up session: billing Phase 4.2 - invoices from the charge webhook + invoice list API

Every successful subscription charge now becomes an invoice, and the Billing owner can list them. Backend
only; the frontend is untouched (4.4).

### What changed
1. **`subscription.charged` webhook creates the invoice** (`routers/payments.py` -> `services/invoices.py::issue_for_charge`).
   Razorpay's docs confirm this event carries BOTH a subscription entity (with `current_start`/`current_end`) and a
   payment entity. Rules, each pinned by a test:
   - Built from the amount **actually charged** (`payment.amount`, `total_paise=`); GST is backed out of it.
   - Dated and numbered by the **payment's own `created_at`** (not when the webhook arrived), so a delayed delivery
     around 31 March still lands in the right financial year.
   - **Plan/cycle and period come from the event's own subscription snapshot**, not the later `subscription.fetch`
     the handler uses for subscription STATE - so a renewal that switched plans is invoiced for the plan billed.
   - Skipped (acknowledged with 200, and logged) when there is nothing to invoice: no payment entity
     (`CHARGED_EVENT_WITHOUT_PAYMENT`), payment not `captured` (`CHARGE_NOT_CAPTURED`), zero/non-integer/bool amount
     (`CHARGE_BAD_AMOUNT`), non-INR (`CHARGE_NOT_INR`).
   - Row lookup: by Razorpay subscription id, then by the owner stamped in `notes` - so a late charge on a
     subscription the customer has since replaced is still invoiced to them. No notes / two owners = not guessed at.
   - **`INVOICE_AMOUNT_MISMATCH` warning** when the charge differs from catalog base + GST. This is how a Razorpay Plan
     created at the base price (forgetting GST) shows up. The invoice is still issued for what was really charged.
   - Idempotent per payment: webhook redelivery, a new event id for the same payment, or two racing deliveries give one
     invoice and burn one number.
2. **A failing invoice can never fail the webhook** (`_issue_charge_invoice`, runs in a savepoint). All Razorpay events
   share one endpoint and Razorpay disables an endpoint that keeps erroring, which would also stop fee-payment events.
   On any error the subscription update still lands, Razorpay gets 200, and `INVOICE_NOT_ISSUED payment=pay_xxx ...` is
   logged at ERROR level. **Watch the logs for `INVOICE_NOT_ISSUED`** - each one is a charge with no tax invoice. To fix one:
   ```
   python -c "from app.database import SessionLocal; from app.models import Subscription; from app.services import invoices; \
     db=SessionLocal(); sub=db.query(Subscription).filter_by(razorpay_subscription_id='sub_...').one(); \
     invoices.issue_invoice(db, sub, plan='basic', cycle='monthly', total_paise=58882, razorpay_payment_id='pay_...'); db.commit()"
   ```
   (Redelivering the event from the Razorpay dashboard also works once the cause is fixed - issuing is idempotent.)
3. **`GET /billing/invoices`** (`limit` 1-200 default 50, `offset`; newest first) and **`GET /billing/invoices/{id}`**.
   Response model `InvoiceOut`: number, kind, plan + label, cycle, description, `base_paise`, `gst_rate_percent`,
   `gst_paise`, `total_paise`, currency, period start/end, `issued_at`. **Managers only** - the institute admin or an
   independent teacher; a teacher who belongs to an institute gets 403. Scoped through the caller's one Subscription row;
   another owner's invoice is a 404, and **a malformed id is a 404 too** (validated as a UUID first - on Postgres a
   non-UUID string would otherwise raise a 500; see the PRE-EXISTING note in the 4.1 entry).
4. `plans.py`: `PAID_PLAN_KEYS`, `CYCLE_KEYS`. No migration (0016 already has everything).

### Verified
- `python -m tests.test_billing_flow`: **58 pass on SQLite** (49 + 9 new). Migration tests 0015 and 0016 pass.
- **PostgreSQL 16.2**: all 9 new tests pass; the only 2 failures are the same pre-existing malformed-id 500s as before
  (`test_parent_cannot_touch_another_childs_fee`, `test_receipts_content_and_isolation`). With the UUID guard removed the
  new scoping test fails on Postgres (and, as expected, not on SQLite) - so the guard is genuinely needed.
- Mutation checks (one guard at a time, originals restored and diffed): 12 of 13 caught - not-captured / bad amount / non-INR
  accepted, receipt-time dating, no owner-notes fallback, no mismatch warning, plan from fetch instead of snapshot,
  invoice failure failing the webhook, unscoped list, unscoped detail, members allowed, wrong ordering. The 1 miss is the
  `db.flush()` before the row lookup: it is belt-and-braces (the notes lookup finds the row anyway), no test can tell.
- NOT verified: a real Razorpay `subscription.charged` delivery. The code reads `payment.entity.id/amount/currency/status/
  created_at` (Razorpay's standard payment entity) and `subscription.entity.current_start/current_end/plan_id/notes`; the docs
  show both entities and the period fields, but the payment fields come from the standard entity, not a captured live payload.
  Phase 5 test-mode run: fire a real charge and look at the invoice + the logs for `INVOICE_AMOUNT_MISMATCH`.

### Known limits (not bugs)
- `/billing/verify` (the browser right after Checkout) does NOT create an invoice - only the webhook does, so the first
  invoice appears when the webhook lands (normally seconds), not instantly.
- A subscribe-during-trial charge happens at trial end and arrives as a normal `subscription.charged` then; the earlier
  `authenticated` event moves no money and creates no invoice.
- **No credit notes.** A refunded subscription payment keeps its invoice; Indian GST expects a credit note for a refund. The app
  has no refund flow for subscriptions yet, so this is parked with the other refund items.
- The invoice is JSON only: no printable page/PDF, and no seller details (GSTIN, legal name, address) or buyer details. Both are 4.4
  (the GSTIN is an owner input - see section A).
- Scoped through the owner's CURRENT Subscription row: an independent teacher who later joins an institute no longer sees their
  own old invoices (the old row is kept, there is just no screen for it).

## Follow-up session: billing Phase 4.3 - upgrade now (prorated), migration 0017

Backend only; the frontend is untouched (4.4). Adds an immediate, prorated plan upgrade that also
works for UPI Autopay subscriptions. Tests: 72 pass on SQLite (58 old + 14 new); on PostgreSQL 16 70 of 72 pass
(the same 2 pre-existing malformed-id 500s from 4.1); migration 0017 up/down/up and `alembic check` clean on PG 16;
`tsc --noEmit` and `vite build` clean.

### How it works (all rules live in `services/upgrades.py`)
- `POST /billing/upgrade/quote {plan}` - read-only price. `POST /billing/upgrade {plan}` - creates a one-off **Razorpay
  Order** for the prorated amount (receipt `upg_<hex>`, notes `kind=plan_upgrade`) and a `plan_upgrades` row (`pending`).
  `POST /billing/upgrade/verify {order_id, payment_id, signature}` - the browser's confirmation after Checkout.
  Billing managers only; create and verify are rate-limited like the other billing writes.
- **Why an Order and not `subscription.edit`:** Razorpay refuses to edit UPI subscriptions (see the 4.0 heads-up), an Order
  works for every payment method.
- **Maths:** `base = (new_base - old_base) x remaining / period`, integer paise, rounded half-up once, on the BASE price;
  GST is added on top afterwards (same rule as every invoice). The period start is derived (one cycle before
  `current_period_end`, we only store the end). A quote under Razorpay's Rs 1 minimum is refused ("too close to renewal").
- **Allowed only when:** active paid subscription, not `cancel_at_period_end`, no scheduled change, higher plan, SAME cycle,
  target plan has a Razorpay plan id. Downgrades and cycle changes stay on `POST /billing/change-plan` (effective at renewal).
- **Applying is idempotent.** The browser's verify and the payment webhook (`payment.captured` / `order.paid`, routed by
  order id BEFORE the student-fee path) both call `upgrades.apply_paid` under a row lock; the row moves pending -> applied
  once. Only a captured payment counts; verify re-fetches the payment from Razorpay and checks order id, status and amount.
- **The paid plan is held:** after an upgrade Razorpay's subscription still reports the OLD plan_id, so
  `subscriptions.held_plan()` keeps the upgraded plan while `current_period_end` still equals the upgrade's `period_end`.
  When the period rolls over the hold releases and Razorpay's plan wins (tested both ways).
- **Next renewal's price:** after the commit, `switch_renewal` tries `subscription.edit(plan_id=new, schedule_change_at="cycle_end")`.
  If refused (UPI) it cancels the old subscription at cycle end and sets `cancel_at_period_end`; the customer then does an
  ordinary `POST /billing/subscribe`, which starts the new subscription at the period end (no double charge). The outcome is
  `plan_upgrades.renewal` = `scheduled` / `reauthorise` / `failed`, shown as `upgrade_renewal` on `GET /billing/me`. It never
  raises (a webhook must still answer 200), runs once per upgrade, and a webhook redelivery retries it if it was missed.
- **Invoice:** a `kind="proration"` invoice via `issue_invoice(total_paise=<amount actually paid>)`. NOTE: this differs from the
  4.2 plan, which said `base_paise=`; passing the real charged amount keeps the invoice equal to the money that moved.
  A failing invoice is logged (`INVOICE_NOT_ISSUED`) and never undoes a paid upgrade.

### Money taken but the upgrade cannot be applied -> manual refund
Status `refund_needed` + an ERROR log `UPGRADE_NEEDS_REFUND order=... payment=... - <reason>` when: the amount differs from the
order, the period changed (renewed/ended) before the payment arrived, the plan is already at or above the target (two paid
orders for one upgrade), or the subscription is gone. **An operator refunds that payment in the Razorpay dashboard by hand.**
The customer is told so on verify (409). There is no refund button or alert yet.

### Files
New: `alembic/versions/0017_plan_upgrades.py` (pure addition, UNIQUE order and payment ids, CHECK total = base + GST),
`app/services/upgrades.py`, `tests/test_migration_0017.py`. Changed: `models.py` (`PlanUpgrade`), `schemas.py` (upgrade schemas,
`BillingStatus.upgrade_renewal`), `routers/billing.py`, `routers/payments.py` (webhook routing), `services/subscriptions.py`
(`held_plan`), `README.md`, the 0015/0016 migration tests (drop the new table / no longer pin head to 0016), `tests/test_billing_flow.py`.

### Known gaps (4.4 / 5)
- No UI yet (4.4): quote dialog, Checkout call, a "subscribe again to continue" prompt when `upgrade_renewal == "reauthorise"`.
- The EXISTING `change-plan` still uses `subscription.edit` and still returns 502 for UPI subscriptions (Phase 5).
- A customer with a scheduled change cannot upgrade now until it takes effect (409).
- No upgrade-now for a billing-cycle change.
- Nothing has run against real Razorpay; the fake client mimics `order.create`, `payment.fetch` and `subscription.edit/cancel`.
- Watch the logs for `UPGRADE_NEEDS_REFUND` and `UPGRADE_RENEWAL_NOT_SWITCHED` (renews at the OLD price - fix in the dashboard).

---

## Follow-up session: billing Phase 4.4 - billing UI (invoices, upgrade now, GST copy) + seller endpoint

Mostly frontend. Tests: 73 pass on SQLite (72 + 1 new); `tsc --noEmit` and `vite build` clean. NOT run: PostgreSQL, a browser,
real Razorpay, and no mutation-check of the new guard (one tiny endpoint). No UI has been seen rendered yet (Phase 5).

### What changed
- **Backend (small):** `GET /billing/seller` -> `{legal_name, gstin, address}` from new env `SELLER_LEGAL_NAME`, `SELLER_GSTIN`,
  `SELLER_ADDRESS` (use `\n` for line breaks; empty until the owner sets them). Billing managers only, same as the invoices.
  Files: `database.py` (settings), `schemas.py` (`SellerOut`), `routers/billing.py`, `.env.example`, one test.
- **`api/client.ts`:** `Plan` gains the GST paise fields; `BillingStatus.upgrade_renewal`; types `Invoice`, `Seller`, `UpgradeQuote`,
  `UpgradeOrder`; functions `listInvoices`, `getInvoice`, `getSeller`, `quoteUpgrade`, `startUpgrade`, `verifyUpgrade`.
- **`lib/money.ts` (new):** `inrPaise` (integer paise -> "Rs 1,234.56", no float maths) and `fmtDate` (moved out of Billing.tsx).
- **`pages/Billing.tsx`:** plan prices read "Rs X + GST / month (Rs Y with 18% GST)"; **Upgrade now** button (higher plan, SAME cycle as
  the current one, no scheduled change) next to "Switch at next renewal" -> quote panel (credit, charge, subtotal, GST, total) ->
  Razorpay Checkout on the one-off order -> `/billing/upgrade/verify`. A verify failure that is not the refund 409 is shown as "payment
  received, plan updates within a minute" (the webhook applies it); the refund 409 is shown as an error. `upgrade_renewal ==
  "reauthorise"` shows a "Subscribe again" card (reuses the normal subscribe flow); `"failed"` shows a short notice. New **Invoices** list
  (managers only) with a "View / print" link.
- **`pages/InvoicePage.tsx` (new), route `/billing/invoice/:invoiceId`:** printable tax invoice outside the Layout (like Receipt), with
  seller name / GSTIN / address, base, GST, total.

### Known gaps
- The invoice shows GST as one line at the rate; no CGST/SGST/IGST split and no place of supply / HSN-SAC code (needs the owner's call).
- The invoice list loads the first 50 (API default) with no paging UI.
- Upgrade-now is offered only for the same cycle, as in 4.3. `change-plan` still 502s for UPI (Phase 5).
- Still nothing has run against real Razorpay or in a browser.

---

## Follow-up session: hand-over prep - shipped WITHOUT Razorpay keys

**Why:** the zip is going to a partner. Razorpay must not be connected, but everything else must work.

### State of the zip
- **No credentials anywhere.** Scanned the whole tree: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`,
  `RAZORPAY_WEBHOOK_SECRET` and the 4 `RAZORPAY_PLAN_*` ids are empty in `.env.example`, no `.env` is included,
  no `rzp_...` key appears in any source file. The Razorpay code is all still here; it just has no keys to use.
- Removed `backend/smoke.db` (a local SQLite file) from the zip.

### What changed (small, so the keyless app behaves properly)
Found by running the app with the real Razorpay client and blank keys: nothing crashed, but (a) students and
parents were still shown a **Pay now** button that then failed with "Couldn't start the payment", and (b) the
`verify` endpoints would have accepted a signature forged with the EMPTY secret (an empty HMAC key is valid).
Not exploitable in practice (no pending order can exist without keys) but wrong, so:
- `services/razorpay_client.py`: `razorpay_configured()` and `require_razorpay()` (503 "Online payments aren't
  switched on yet.").
- Students/parents: `online_payment_available` is false without keys, so they see "Pay the teacher directly";
  `create-order` answers the same friendly 409 as an institute with no payout account.
- `POST /billing/subscribe`, `/billing/verify`, `/billing/upgrade`, `/billing/upgrade/verify`,
  `/payments/verify`, `/parents/verify` return 503 without keys, before any signature check. The webhook already
  refused without its secret.
- Still working with no keys: login, batches, attendance, tests, plans listing, trial, fee records, **manual
  (cash/UPI) payments and part-payments, receipts**, reminders.
- `cancel` and `change-plan` are not guarded (an existing subscription cannot exist without having had keys).

### To connect Razorpay later
Put the keys, webhook secret and 4 plan ids in the real `backend/.env` (never in git) - no code change. Then work
through section B and Phase 5 below. The startup log warns if keys are set with commission 0.

### Verified
- `python -m tests.test_billing_flow`: **74 pass on SQLite** (73 + 1 new). The new test blanks the keys and checks
  all of the above, including that no call reaches Razorpay and that forged-empty-secret signatures are refused.
  It also passes on **PostgreSQL 16**. Mutation-checked: removing the key check in my-fees, create-order,
  payments-verify, subscribe and billing-verify each made it fail (the two upgrade endpoints' guards are not
  individually mutation-tested).
- Migration tests 0015/0016/0017 pass. Frontend not touched this session (previous `tsc` and `vite build` were clean).
- PostgreSQL, whole suite (earlier this session, before this change): 71 of 73; the 2 failures are the known
  malformed-id 500s listed under Phase 5. Empty-Postgres `alembic upgrade head` still fails at 0001
  (`type "classstatus" already exists`) - re-confirmed.
- Also still open and re-confirmed: CORS is `allow_origins=["*"]` in `main.py` (tighten before a public deploy).

---

## WHAT TO DO NEXT (billing) - last updated after Phase 4.4

Billing work is split into 5 phases. Each ends with tests, `tsc`, `vite build` and a HANDOFF entry.

| Phase | Scope | Status |
|---|---|---|
| 1 | Harden: rate limits, gate Free-plan reminders, commission warning | DONE |
| 2 | Parents can pay their child's fees | DONE |
| 3 | Fee lifecycle: ledger, partial payments, receipts, refund webhook, fee-created + receipt notices | DONE |
| 4.0 | Cheap fixes: rate-limit verify endpoints, reminder amount variable | DONE |
| 4.1 | GST + invoice table, migration 0016, numbering, "+ GST" in plan catalog | DONE |
| 4.2 | Invoices created from the `subscription.charged` webhook + invoice list/detail API | DONE |
| 4.3 | Upgrade-now with proration (backend, works for UPI; charge becomes a `kind="proration"` invoice), migration 0017 | DONE |
| 4.4 | Billing UI: invoice list/detail (+ printable page, seller GSTIN), upgrade-now dialog (quote -> Checkout -> verify, "subscribe again" prompt for `upgrade_renewal == "reauthorise"`), "+ GST" copy; `client.ts` types/functions added; plus `GET /billing/seller` | DONE |
| 5 | Go live: fix migration chain, real Razorpay test-mode run, Postgres, browser check | **NEXT** |

### A. Decisions only the owner can make (blocking or money-affecting)
1. **Platform commission** (`FEE_PLATFORM_COMMISSION_BPS`, currently 0). At 0 every online fee payment
   costs you Razorpay's fee. Choose a % covering Razorpay's fee + GST on it before enabling online fees.
2. ~~GST on subscriptions~~ DECIDED in 4.0: added on top, 18%. **Still yours:** Pro yearly now totals Rs 17,688.20, above
   the Rs 15,000 UPI Autopay no-PIN limit - lower its base to <= Rs 12,711 or accept a PIN each year (see the 4.1 entry).
   Also needed for a valid tax invoice: set `SELLER_LEGAL_NAME`, `SELLER_GSTIN`, `SELLER_ADDRESS` in env (4.4 prints them on the invoice page).

### B. Setup outside the code (the app will not fully work until these are done)
3. Razorpay webhook: tick **`refund.processed`** (new in Phase 3) in addition to the existing events.
4. Meta Business Manager: create and get approved `fee_created` and `payment_receipt` WhatsApp
   templates (4 body variables each; exact order in the Phase 3 entry). Until then notices go by SMS.
5. Route: each institute/teacher still needs a KYC'd linked account set by hand (`set_payout_account`).
   There is no self-serve onboarding.
6. Real prices and limits in `plans.py` (BASE prices, excluding GST); create the 4 Razorpay Plans at **base + GST** (exact
   paise in `GET /billing/plans` -> `total_*_paise`) and paste their ids into env.

### C. Phase 4 - subscription completeness (next)
7. ~~Upgrade now with proration~~ API DONE in 4.3 (`/billing/upgrade/quote|upgrade|upgrade/verify`); the dialog is DONE in 4.4.
8. ~~Invoice list~~ API DONE in 4.2 (`GET /billing/invoices`); the screen is DONE in 4.4.
9. ~~GST on invoices~~ - DONE in 4.1 (table, numbering, maths) + 4.2 (rows from the webhook); shown in 4.4.
Likely files for 4.4: `webapp/src/pages/Billing.tsx`, `webapp/src/api/client.ts`.
Add tests to `tests/test_billing_flow.py`, mutation-check each rule, then append a HANDOFF entry.

### D. Phase 5 - go-live verification (nothing below has ever been done against real services)
10. **Fix the migration chain on an empty PostgreSQL** (fails at 0001 and 0005 - see the WARNING above).
    Not needed for an existing DB at 0012+.
11. **Run the whole suite on PostgreSQL**: `TEST_DATABASE_URL=postgresql+psycopg://... python -m tests.test_billing_flow`.
    Phases 1-3 were only run on SQLite. **4.1 ran the full suite on PG 16.2: all pass except 2 pre-existing
    malformed-id 500s (see the 4.1 entry) - fix those here.** Postgres-specific risks: `with_for_update` row locks in the
    payment/refund path, UUID comparisons, migration 0015 backfill.
12. **Real Razorpay test-mode run**: subscribe, webhook delivery, Route transfer on a fee payment,
    Checkout popup (student and parent, with and without an amount), a real refund -> `refund.processed`.
13. **Click through the UI in a browser**: Pay with amount box, receipt page + print, teacher
    "Record payment", Billing page. No UI has been seen rendered in any session so far.
14. Real WhatsApp/SMS send of a fee-created and a receipt notice once templates are approved.

### E. Smaller known gaps (do when convenient)
- ~~verify endpoints unlimited~~ DONE in 4.0. Login/OTP and the rest of the app still have no rate limit.
- Daily overdue reminder: code now supports a variables template (4.0) but defaults to the old one. Create
  the Meta template and flip `FEE_REMINDER_TEMPLATE` / `FEE_REMINDER_TEMPLATE_VARS` (see the 4.0 entry).
- Refunds can only be issued from the Razorpay dashboard; there is no refund button in the app.
- Teacher "Record payment" is a plain browser prompt box.
- Two payers racing partial orders can overpay (flagged, not prevented).
- Abandoned (pending) ledger rows accumulate; harmless, could be pruned.
- A teacher who joins an institute keeps an old Subscription row. (The platform-admin panel now exists; see the 2026-10-25 entry.)
- ~~Malformed ids give 500 on Postgres~~ DONE (DataError -> 404, QA fix pass).
- Charges made before migration 0016 have no invoice; decide whether to backfill (needs the real payment amounts from Razorpay).
- Watch the logs for `INVOICE_NOT_ISSUED` / `INVOICE_AMOUNT_MISMATCH` (4.2) and `UPGRADE_NEEDS_REFUND` / `UPGRADE_RENEWAL_NOT_SWITCHED` (4.3, needs a manual refund / dashboard fix); there is no alert on them yet.

- (2026-10-25) Platform admin: see "Still open" in that entry (admin ban date not shown in rows, stats load all subscriptions in Python, no payment-reminder messages before the ban).

### F. Rules for whoever continues
- Fee paid/unpaid state changes ONLY through `services/fee_ledger.py`. Never set `FeeRecord.amount_paid /
  is_paid / paid_at` elsewhere.
- Tests: `python -m tests.test_billing_flow` (74 pass) and `python -m pytest tests/test_fixes.py` (11 pass), `python -m tests.test_migration_0015`, `..._0016`, `..._0017`.
  Platform admin / lifecycle (2026-10-25): `python -m pytest tests/test_access.py tests/test_admin.py tests/test_migration_0019.py`. Full suite is now `pytest tests` (133 pass). The 0015/0016/0017 migration tests upgrade to 0018, not head (they build the DB from current models, so head would re-create the 0019 tables).
  Run with `timeout` and mutate one guard at a time (a long all-in-one mutation run once timed out and
  left a broken guard in the source - always confirm originals are restored).
- Append a new `## Follow-up session:` entry per change; update this section's table and lists.
- Invoices: only create them through `services/invoices.py` (`issue_invoice` / `issue_for_charge` - numbering + idempotency live
  there), pass the real charged amount as `total_paise=`, never edit an invoice once issued. Never let invoicing raise out of the
  webhook (see `_issue_charge_invoice`).

## Follow-up session: Claude (sandbox QA + fix pass, 2026-10-20)

**Asked:** full sandbox QA of the teacher, student, parent and institute-owner windows (real browser, Asia/Kolkata, SQLite + Postgres 16), then fix what was found. Findings are in the QA report that came with this zip.

**What changed (backend, `backend/app/`)**
- **Timezones:** new `timeutil.py` (`utcnow`, `fmt_local`, `DISPLAY_TIMEZONE`, default Asia/Kolkata). `schemas.py` has `UtcIn` (aware -> naive UTC) and `UtcOut` (serialised with trailing `Z`). Class/attendance/attempt times use them; WhatsApp/SMS text is formatted in local time. Fee `due_date` stays date-only on purpose.
- **Classes:** end must be after start; cancel rejects already cancelled/completed; reschedule only for effective-scheduled; `effective_status` marks past scheduled classes `completed`; new `GET /classes/my` for students.
- **Attendance:** rejects cancelled / not-yet-started classes and students outside the batch; dedupes; empty marks 422; summary ignores cancelled classes.
- **Tests:** `/start` uses `_visible_test_for` (tenant + batch); resumes an open attempt; `TEST_MAX_ATTEMPTS` (default 1 -> 409); server timer (`duration + TEST_SUBMIT_GRACE_SECONDS`, `seconds_left` in payload); answers deduped by `question_id`; new `GET /tests/my-attempts`; analytics counts skipped questions; test document URL must be `/uploads/..` or http(s); magic-byte check on uploads.
- **Auth:** phone normalisation (`Phone` type); student/parent login checks every phone match against the secret and returns 409 `{choices:[{student_id,label}]}` when several match (client retries with `student_id`); login endpoints rate-limited (`RATE_LIMIT_LOGIN_PER_MIN`, default 10).
- **Deletes:** `services/cleanup.py` (`delete_student` refuses if any paid payment exists, else removes fees/attendance/attempts; `detach_teacher`). `main.py` turns Postgres `DataError` (malformed ids) into 404.
- **Owner tooling:** `GET/POST /institute/batches`, `DELETE /institute/students/{id}`; a teacher may add students to batches they created.
- **Migrations:** 0001 enums `create_type=False`; 0005 UUID types; new `0018_align_id_columns_to_uuid` (Postgres-only, idempotent). `alembic upgrade head` now works on an empty Postgres and `alembic check` shows no drift.

**What changed (webapp, `webapp/src/`)**: `api/client.ts` (exports `BASE_URL`, `toLocalInput`, `resolveApiUrl`, `AccountChoiceError`, new endpoints); Student/Parent login account picker + 429 message; ScheduleClass (local-time prefill, required fields, end>start, error text); MarkAttendance (hides cancelled/future classes, shows save errors); TakeTest (countdown + auto-submit, doc URL resolved against API, "awaiting grading", start/submit errors); StudentHome (Classes + My results); ManageStudents (Delete, Reset PIN); InstituteDashboard (owner checkbox, batches, per-teacher batch assignment, errors); new `InstituteStudents` page at `/institute/students` + enabled Students tab.

**Verified:** `tests/test_fixes.py` (11 new) + billing suite: 87/87 on SQLite, 85/85 on Postgres (`TEST_DATABASE_URL`, fixes+billing). `npx tsc --noEmit` clean, `npm run build` ok. Real browser (Chromium, IST): owner created batch, teacher (with batch) and student from the UI; teacher typed 16:00 -> shows 16:00 (DB 10:30 UTC), reschedule-confirm without edits no longer drifts; student sees class + countdown + score + results history, retake blocked.

**Behaviour changes to know about:** one attempt per test by default (set `TEST_MAX_ATTEMPTS`); login phones are stored/compared as digits only - rows created earlier with `+91`/spaces may need a one-off clean-up; cancelling a past class is now an error.

**Still open:** batch rename/delete and delete-test UI; password-reset still picks the first student on a shared phone (`_lookup_account`); notifications still sent sequentially; Razorpay, WhatsApp/Twilio, Android lock plugin and the fee-reminder cron untested; owner "Analytics" tab still disabled.

## Follow-up session: Claude (platform admin + account lifecycle, 2026-10-25)

**Asked:** a founder-only platform admin panel (two logins, not linked from the app) with headline numbers and per-account controls, plus an automatic account lifecycle that limits and then bans accounts that stop paying. Spec: `docs/superpowers/specs/2026-10-20-platform-admin-design.md`, plan: `docs/superpowers/plans/2026-10-21-platform-admin.md`.

**Lifecycle (`backend/app/services/access.py`).** A trial/paid plan runs to its period end, then a **3-day buffer** (still fully active), then **15 days of limited grace** (`LIMITED_GRACE_DAYS`; logins work, but attendance marking/analytics, creating tests, starting a NEW test attempt and test analytics are refused with 402; an already open attempt can still be resumed and submitted), then **ban** (403 on every authenticated route of that account and everyone under it; payers can still reach Billing). A payment restores access. A **manual (admin) ban** is separate: it is not lifted by payment, only by "Lift ban". Free-tier / never-paid accounts get their clock from the enforcement start date.

**ENFORCEMENT_START (safe default).** `ENFORCEMENT_START` in `backend/.env` (ISO date = midnight UTC). Blank/unset = enforcement disabled: nothing changes for any account. When set, the lifecycle clock for any lapsed account is `max(period end, ENFORCEMENT_START)`, so accounts already unpaid/on free at release get the 3-day buffer, then 15 days grace, ban 18 days after the release date.

**What changed, per task**
- **T1 schema (migration 0019, `models.py`, `database.py`):** tables `platform_admins`, `admin_audit_log`; `subscriptions.grace_until / admin_banned / admin_ban_reason / admin_banned_at`; `created_at` on teachers and students; settings `enforcement_start`, `limited_grace_days`. Test `tests/test_migration_0019.py`. Migration tests 0015/0016/0017 now upgrade to 0018 instead of head (accepted deviation, see above).
- **T2 access rules (`services/access.py`):** `access_for_owner/access_for_subscription` -> `Access(state, reason, grace_starts_at, ban_at)`; `assert_not_locked(db, owner, *, billing=False, payer=False)`, `assert_full_access(db, owner, what)`. `plan_for_owner` hooks in. 12 tests in `tests/test_access.py`.
- **T3 enforcement (`auth.py`, `main.py`, routers attendance/tests/billing):** lock checks in the teacher, student, parent and institute-admin dependencies; grace guards on the endpoints listed above; `BillingStatus` gains `access_state`, `access_reason`, `ban_at`; CORS exposes `X-Account-Status` and `X-Account-Can-Pay`.
- **T4 admin identity (`routers/admin.py`, `auth.get_current_platform_admin`, `scripts/create_platform_admin.py`):** `POST /admin/login` (own token role `platform_admin`, rate limited); admin tokens are rejected by every other route and vice versa.
- **T5 admin API (`routers/admin.py`, `timeutil.month_start_utc`):** `GET /admin/stats`, `GET /admin/accounts?status=`, `POST /admin/accounts/{id}/extend-grace | ban | lift-ban`; every mutation writes one `admin_audit_log` row.
- **T6 frontend:** `/admin-login`, `/admin` (stats tiles + account table with extend/ban/lift), `/account-locked`, `AccessBanner` in Layout, axios interceptor for the lock headers.
- **T7:** small polish fix commit (a platform_admin at `/` is sent to `/admin`; AdminDashboard clears a stale error on refresh; AdminLogin shows API `detail`, "Wrong phone number or password" only on 401, "Could not reach the server. Try again." with no response), plus these docs.

**Rulings made during the build**
- R1: payment-ban response carries `X-Account-Status: banned_payment`; `X-Account-Can-Pay: 1` only for payers (institute admin, independent teacher). Payer message "Your plan wasn't renewed. Renew in Billing to restore access."; others "This account is inactive because the plan wasn't renewed. Please contact your institute." Admin ban: `banned_admin`, "This account has been suspended. Please contact Wandor support.", never Can-Pay. The lock screen shows the Billing link only when Can-Pay was seen.
- R2: only institute admins and independent teachers get Billing during a payment-ban; teachers inside an institute are locked from Billing too.
- R3: `create_platform_admin` normalises the phone (`schemas.normalize_phone`) so login matches; the script is an idempotent upsert.
- R4: `grace_starts_at` and `ban_at` are set whenever the account has lapsed, including during the 3-day buffer (state still "active"); both None when not lapsed.
- R5: commit trailer convention.
- T3: `/tests/{id}/start` blocks only NEW attempts in grace; resuming an open in-time attempt still works (submit alone is useless without the questions).
- T5: the account list keeps free-tier rows and expired trials (founders must be able to extend/ban the accounts that sit in grace/ban after release); `is_paying` on each row and the stats headline share `_is_paying()`. Manual ban is allowed for any independent teacher or institute owner (not only paid plans); students, parents and in-institute teachers are not reachable (ids are subscription ids, unknown -> 404).

**Founder-facing facts:** parents are not counted in "Gained this week" (footnote on the dashboard). Teachers and students that existed before migration 0019 have no signup date (`created_at` NULL), so they never count as "gained"; only accounts created after the migration do. Money tiles are IST-month based (`month_start_utc`).

**Verified (2026-10-25):** full backend suite 130 passed on SQLite and 130 passed on Postgres 16 (fresh db each); `alembic upgrade head` on an empty Postgres runs 0018 -> 0019 with no error, `alembic current` = 0019 (head), `alembic check` = "No new upgrade operations detected."; `npx tsc --noEmit` and `npm run build` clean. Browser (Playwright, IST, SQLite) in Task 6: admin login, tiles matched seeded invoices, extend grace, manual ban + lift, payment-ban lock screen with Billing link, grace banner. NOT browser-tested: the non-payer locked variant (institute teacher under payment-ban), and the T7 polish fixes (typecheck/build only).

**Still open (deferred minors)**
- No test of `plan_for_owner` outside grace (active paid / banned fall-through).
- No HTTP test for an institute student in grace or an ownerless student; student/parent requests cost one extra subscription query.
- No test showing `/admin/login` rate limiting; admin login skips `verify_password` for an unknown phone (same as the other logins) - timing difference.
- `admin_banned_at` is not exposed in account rows; admin-banned rows have `ban_at` null (UI shows "-"); `extend_grace` audit old value is the effective ban date.
- `/admin/stats` and `/admin/accounts` load all subscriptions into Python (access state is date logic); fine now, will not scale.
- pydantic 422s return a list `detail` (app-wide behaviour).
- Task 1 minors: `test_migration_0019` upgrades to head but asserts 0019 (pin it to 0019); brittle 'NUMERIC(), UUID' string match; stale comment in the 0016 test; env leak via `setdefault`.
- `AccessBanner` refetches `/billing/me` per Layout mount. `alembic check` on SQLite is never clean (UUIDs reflect as NUMERIC, pre-existing); use the Postgres check.
- No reminder messages are sent before the buffer/grace/ban dates; the lifecycle is silent apart from the in-app banner.
- A subscription with status expired/pending restarts its lapse clock at the release date.
- A free-tier account in grace gets pro limits (`TRIAL_PLAN`).
- The Billing page shows the "Free" label for a paying account in grace (`billing.py` uses `effective_plan`).
- Spec says "15-day grace starting release day"; the build is 3-day buffer + 15 days (ban at release + 18 days). Confirm with the founders.
- Admin list/stats load all subscriptions in Python.
- Admin login does no hash check for an unknown phone (timing).
- `tests/test_migration_0019.py` asserts head == 0019 and will break when 0020 lands.

**Added in the fix wave (2026-10-25, after review)**
- Accounts with no Subscription row were invisible to the admin panel but still banned by the lifecycle. Migration 0019 now backfills a `plan='free', status='active'` row for every institute and every independent teacher lacking one (idempotent; downgrade keeps them), and `subscriptions.start_trial` always leaves a row (free/active when `TRIAL_DAYS=0`; never restarts a trial). Tests: `test_migration_0019.py`, `test_access.py::test_start_trial_always_leaves_a_row`, `test_admin.py::test_account_without_prior_row_...`.
- `apply_razorpay_subscription` clears `grace_until` when the result is active with a future period end (a founder extension no longer outlives the payment; `admin_banned` untouched).
- README release checklist order fixed (migrate before creating founder logins).

## Frontend redesign (Neo-Constructivist)
- New public landing at `/` for logged-out visitors (`pages/Landing.tsx`, `landing.css`, scoped under `.lp`). Role picker moved to `/enter` (`RoleSelect.tsx`; Student and Parent are now separate rows).
- App-wide tokens re-skinned in `index.css` (ivory #F2EFE6, ink #111, red #D62828, Archivo variable width). Fonts are self-hosted via @fontsource (works offline in Capacitor). Google Fonts link removed.
- Landing ignores dark mode on purpose. Inner pages (27) were only re-skinned through tokens, not redesigned.

## Follow-up session: Claude (security + frontend review, 2026-11-01)

**Asked:** review the live app (https://wandor-sage.vercel.app/ is a client-rendered shell, so the review was done on the code), then a frontend review. Repo: github.com/saptarshiroy2007-sketch/Wandor (the uploaded zip `Wandor-main (2).zip` was byte-identical in content to the repo: same 128 files, no diff).

**Code changed this session: NONE.** Review only. Everything below is a to-do list, not done work.

**Verified:** `npx tsc --noEmit` clean; `vite build` OK (one JS chunk, 348 KB / 104 KB gzip, 30 pages statically imported). **Not run / not read:** backend tests, the app in a browser, `services/upgrades.py` + `services/subscriptions.py` proration/renewal logic, models/migrations, most non-billing pages. Findings marked (unverified) were inferred from reading, not reproduced.

### What is solid (do not "fix")
- Razorpay webhook + checkout signatures use `hmac.compare_digest`; empty webhook secret is refused (503).
- Webhook is idempotent (event-id dedupe, IntegrityError race fallback, invoices keyed on payment id).
- Role-isolated JWTs (separate scheme + `role` claim per role). OTPs hashed, `secrets`, 10 min TTL, 5 attempts.
- Uploads check magic bytes. Rate limiter exists. Alembic migrations in place.

### Backend / deploy findings (most important first)
1. **Local-disk uploads are ephemeral** on Render-style hosts: `STORAGE_BACKEND` defaults to `local`. Locked-test PDFs and photos vanish on redeploy. Use S3/R2 (`services/storage.py`).
2. **Possible stored XSS via upload:** `_local_save`/`_s3_save` keep the client's filename extension; only the first bytes are checked. `x.html` starting with `%PDF` passes and is served as HTML from the API origin. Derive the extension from the validated type (`routers/uploads.py`, `services/storage.py`).
3. **`/uploads` is a public static mount** (`main.py`): locked-test documents are fetchable by anyone with the (unguessable) URL, outside the lock.
4. **Rate limiter behind a proxy:** keyed on `request.client.host`; unless uvicorn runs with proxy headers every user shares one IP bucket (login 10/min for everyone) or the limit is useless. Counters are per-process memory (`ratelimit.py`).
5. **Parent PIN brute force (unverified):** length of `PinStr` not checked; per-IP limit alone is weak for a short PIN. Add per-account lockout.
6. **OTP send cost abuse (unverified):** cooldown is per phone only; confirm the OTP-request endpoints sit behind an IP rate limit.
7. **CORS is `*`** (`main.py`, comment says tighten). Lock to the Vercel domain.
8. **Frontend falls back to `http://localhost:8000`** if `VITE_API_BASE_URL` is unset (`api/client.ts`). Confirm it is set in Vercel.
9. **Tokens in localStorage, 24 h expiry** (`access_token_expire_minutes=1440`). Acceptable for Capacitor, but makes any XSS (finding 2) a session leak.
10. **Lifecycle date:** README example `ENFORCEMENT_START=2026-11-01` is today; unpaid accounts hit ban at +18 days (about 2026-11-19). Owner decision before setting it.

### Frontend findings (most important first)
F1. **`lib/razorpay.ts` rejects on `payment.failed`**, but Checkout lets the user retry inside the same modal. A later success calls `handler` on an already-settled promise, so it is ignored: the browser never calls `verify`, the UI shows an error although money moved, and only the webhook fixes state. Affects Billing (subscribe, upgrade) and `PayableFees`. Fix: do not reject on `payment.failed` (surface the message, keep waiting); reject only on dismiss.
F2. **Upgrade price can drift from the quote** (`Billing.tsx` `handleUpgrade`): button shows `quote.total_paise`, but `startUpgrade(plan)` sends only the plan and Checkout uses the new order's `total_paise`. (Unverified whether the server compares.) Fix: send the expected total, server returns 409 on mismatch, UI re-quotes.
F3. **No 401 handling** (`api/client.ts` interceptor only handles 403 lock states; route guards only check token presence). An expired token leaves users on broken pages with generic errors. Add: on 401 clear storage and redirect to that role's login.
F4. **`TakeTest.tsx`:** (a) countdown is a chained `setTimeout` decrementing `seconds_left`, so it drifts when the tab/phone sleeps; compute from a deadline timestamp. (b) MCQ answers live only in memory; refresh loses them (persist or autosave). (c) `flagAttempt` in the `leaveAttempt` listener has no try/catch: offline means an unhandled rejection and a lost flag; queue and retry. (d) Submit has no disabled/loading state and no unanswered-questions confirm. (e) On web `LockTask` is a no-op, so a locked-document test has no protection; show a clear notice or require the app. (f) iframe has no `sandbox`. (g) `<a href="/home">` does a full reload; use `Link`.
F5. **Forms:** 76 inputs, 40 labels, 3 `autoComplete`/`inputMode`. Login fields (phone, PIN) use placeholders only, no `type="tel"`/`inputMode="numeric"`/`autoComplete`: wrong mobile keyboard, no password-manager support. The settings gear in `Layout.tsx` has only a `title`, no `aria-label`.
F6. **Inconsistent date parsing:** `lib/money.ts fmtDate` appends `Z` (naive = UTC) while `PayableFees.tsx` and others use `new Date(f.due_date)` (local). Backend `due_date` is a naive `DateTime`, so shifts of up to 5.5 h in IST, which can mark "overdue" early or late. Centralise one parser.
F7. **Money units differ:** billing is integer paise (`inrPaise`), fees are float rupees (`PayableFees` `inr`, part-payment amount sent in rupees). Works today; prefer paise end to end for part-payments.
F8. **Billing polish:** after "Payment received" it refreshes once after 5 s (poll about 30 s instead); "Switch at next renewal" shows no busy label when "Upgrade now" is also shown; `<Link><button/></Link>` nests interactive elements.
F9. No React error boundary; no route code-splitting (fine at 104 KB gzip; lazy-load admin/billing/CreateTest later).
F10. 63 `any` usages; low priority.

### Suggested order for the next session
1. F1 (payment retry bug) and F3 (401 handling): small, high value.
2. Backend 1, 2, 3 (storage, extension, public uploads) before real users.
3. Backend 4 + 7 + 8 (proxy-aware limits, CORS, API base URL) at deploy time.
4. F2 after reading `services/upgrades.py` to see whether the server already checks the amount.
5. F4, F5, F6 as a "student-facing robustness" pass.
6. Then the deferred deep read of `upgrades.py` / `subscriptions.py` (owner's stated current focus).

### Open decisions for the owner
- `ENFORCEMENT_START` date (see backend 10) and the spec mismatch already noted above (3-day buffer + 15 days).
- Whether locked tests may run on web at all (F4e).

### How to resume in a different account
Clone the repo, read this file's last three sections, then start at "Suggested order" above. Frontend: `cd webapp && npm install && npx tsc --noEmit && npm run build`. Backend tests: from `backend/`, `python -m tests.test_billing_flow` (see README for the migration tests). Per the standing rule, append a new `## Follow-up session` section after finishing any change.

## Follow-up session: Claude (review fixes implemented, 2026-11-01)

**Asked:** implement the fixes from the review above, within a limited budget, and hand over the updated app as a zip with this file. Finding numbers below (F1.., Backend 1..) refer to the review section just above.

### Done
**Frontend (`webapp/src`)**
- **F1 payment retry bug:** `lib/razorpay.ts` no longer settles on `payment.failed` (Checkout allows a retry in the same window). It resolves on success and rejects only when the window closes: `CheckoutDismissed` if nothing failed, otherwise an `Error` with Razorpay's last failure text.
- **F3 expired login:** `api/client.ts` response interceptor: on a 401 from any request whose URL is not login/signup/password-reset/forgot/otp, while a token is stored, it clears `wandor_token`/`wandor_role`/can-pay and goes to that role's login page (`loginPathFor`).
- **F2 upgrade price:** `startUpgrade(plan, expectedTotalPaise)` sends the quoted total; `Billing.tsx` handles a 409 "price changed" by showing the message and re-quoting. (Server side below.)
- **F4 `pages/TakeTest.tsx` (rewritten):** deadline-based countdown (also re-ticks on tab visibility); MCQ answers mirrored to `sessionStorage` per attempt; failed leave-attempt flags are queued and retried (before the next flag and before submit); Submit has a busy state, confirms when questions are unanswered, auto-submit at 0 retries every 5 s at most; `Link` instead of `<a href>`; a visible warning when a locked-document test runs in a browser (`Capacitor.isNativePlatform()` false).
- **F5 forms:** the five login pages got `type="tel"`/`inputMode`/`autoComplete`/`aria-label`; settings gear has `aria-label`. PIN fields are deliberately NOT numeric (`PinStr` is 4-128 chars, can be a password).
- **F6 dates:** new `parseUtc()` in `lib/money.ts` (no zone designator means UTC) used for every API timestamp that is displayed or compared (23 call sites in 10 files). Form inputs in `ScheduleClass.tsx`/`AdminDashboard.tsx` still use local `new Date()` on purpose.
- **F8 Billing:** payment-received states re-check at 5/12/25 s (`refreshSoon`); "View / print" is a real button, not a button inside a Link.
- **F9:** `components/ErrorBoundary.tsx` wraps the router in `main.tsx`.

**Backend (`backend/app`)**
- **Backend 2 (upload XSS):** `routers/uploads.py` `_check_magic` now returns the extension derived from the file's bytes (`.pdf`/`.png`/`.jpg`); the stored name no longer uses the client's filename.
- **Upgrade price check (F2 server side):** `UpgradeRequest.expected_total_paise` (optional); `POST /billing/upgrade` answers 409 "The price changed since you viewed it..." BEFORE creating any Razorpay order if it differs from the live quote.
- **Backend 7 CORS:** new setting `CORS_ORIGINS` (comma list; default `*` so nothing breaks until you set it).
- **Backend 4 proxy IPs:** new setting `RATE_LIMIT_TRUST_FORWARDED_FOR` (default false). When true, per-IP limits use the LAST `X-Forwarded-For` hop (what your own single proxy appended). Only enable behind exactly one trusted proxy.
- Added `backend/.env.example` (README referenced it but it was missing from the repo).
- New tests: `backend/tests/test_review_fixes.py` (4 tests: upload extension, hostile bytes rejected, stale-price 409 with no order created, forwarded-for identity).

### Verified
`npx tsc --noEmit` clean; `vite build` OK (351.6 KB JS, 105.4 KB gzip); `python -m pytest tests -q` from `backend/`: **137 passed** (133 existing + 4 new, about 107 s). `pytest` is not in `requirements.txt`; `pip install pytest` first.

### NOT verified (be honest with yourself before shipping)
- Nothing was run in a real browser or on a device. The TakeTest rewrite, the 401 redirect, the retry-in-Checkout behaviour and the login-field changes have only been type-checked and built, not clicked through. Razorpay Checkout's retry flow in particular needs a test-mode payment (use a failing then a succeeding test card in the same window).
- `Capacitor.isNativePlatform()` is used on the test screen; confirm it reports true inside the Android wrapper.
- Files already uploaded before this change keep their old extensions; check existing `/uploads` content for anything that is not pdf/png/jpg.

### Still open (not done this session)
- **Backend 1:** local-disk uploads are ephemeral; set `STORAGE_BACKEND=s3`. **Backend 3:** `/uploads` is a public static mount (locked-test PDFs fetchable by URL). **Backend 5** (parent PIN lockout) and **6** (OTP send cost abuse) still need a check/fix. **Backend 9** (tokens in localStorage) accepted for now. **Backend 10** (`ENFORCEMENT_START` date) is an owner decision.
- **F4f** iframe `sandbox`: skipped because it can break browsers' built-in PDF viewers; test on a device first. A locked-document test on web is now only warned about, not blocked.
- **F7** paise vs rupees for fees, **F10** `any` usage, route code-splitting.
- The earlier deferred deep read of `services/upgrades.py` / `subscriptions.py` is still pending.

### To turn the new settings on in production
`CORS_ORIGINS=https://wandor-sage.vercel.app`, `RATE_LIMIT_TRUST_FORWARDED_FOR=true` (only if behind one proxy), `STORAGE_BACKEND=s3` (+ S3 vars), and `VITE_API_BASE_URL` in Vercel (the frontend falls back to `http://localhost:8000` if unset).

### How to resume in a different account
Unzip, read the last two sections of this file, run `cd webapp && npm install && npx tsc --noEmit && npm run build` and `cd backend && pip install -r requirements.txt pytest && python -m pytest tests -q`. Then continue from "Still open". Append a new `## Follow-up session` section after any change, per the standing rule at the top.

## Follow-up session: Claude (login loading screen, 2026-11-01)

**Asked:** the login pages sat static for a while with no feedback (likely the backend waking from idle plus the request itself). Add a loading page with an animated Wandor logo.

**Changed (frontend only, no backend change):**
- New `webapp/src/components/LoadingScreen.tsx` + `components/loading.css` (all classes prefixed `ld-`). Full-screen overlay (`position: fixed`, z-index 1000): ink "W" tile with a red bar sweeping its bottom edge, a quarter-turning ring carrying a red square, a staggered "WANDOR" wordmark, and five roll-call boxes that tick over in red. Uses the existing tokens (`--paper`, `--ink`, `--signal-red`, `--font-display`) so dark mode works.
- It cycles a role-specific message every 2 s (`messages` prop), and after 6 s (`slowAfterSeconds`) shows "Waking the server..." to explain a cold start. It appears after a 0.2 s delay (CSS `animation-delay`) so a fast login never flashes it. `role="status"`, `aria-live="polite"`; `prefers-reduced-motion` turns the animation off.
- Wired into `Login`, `StudentLogin`, `ParentLogin`, `InstituteLogin`, `AdminLogin`: `loading` state set true before the request and false in a `finally`.
- `/mnt/user-data/outputs/loading-preview.html` (also in the zip root) is a standalone page to watch the animation without logging in (it uses a fallback font instead of Archivo).

**Verified:** `tsc --noEmit` clean; `vite build` OK (353.5 KB JS, 106.0 KB gzip). **Not verified:** not seen in a real browser/device by me; animation timing and look are untested beyond the code. The loader ends when the request ends; the dashboard's own data load after login is still unmasked (a possible next step is a shared page-level skeleton/loader).

**Not done:** other slow moments (signup OTP, forgot-password, dashboards) have no loader yet; reuse `<LoadingScreen messages={[...]} />` the same way.

**Other small UI/UX ideas proposed this session but NOT implemented (pick up here):**
1. "Your session expired, please log in again" message on the login pages. The 401 interceptor in `api/client.ts` currently just redirects silently; it could add `?expired=1` and each login page could show the message.
2. Show/hide toggle on the PIN and password fields of the five login forms (useful on phones).
3. Fee payment flow (`components/PayableFees.tsx`): a clear "Pay ₹X" confirmation line before Checkout opens, and errors shown next to the fee row instead of at the top of the list.
4. Billing page (`pages/Billing.tsx`): "Switch at next renewal" shows no busy label when "Upgrade now" is also visible.
5. A shared loading and empty state for the main lists (dashboards, students, fees) so screens do not flash blank. Same component idea as `LoadingScreen`, but inline rather than full-screen.

**Not verified in this session:** the loading screen and the other frontend changes above have not been seen in a real browser or on a device.

## Follow-up session: Claude (UI polish, 2026-11-01)

**Asked:** do the five UI/UX ideas left over from the loading-screen session. The owner asked to KEEP the open items (1-5 below) in this file untouched, so they are carried forward verbatim in "Still open".

### Changed (frontend only, no backend change)
New shared pieces in `webapp/src/components/` (CSS in `ui.css`, all classes prefixed `ui-`):
- `PasswordInput.tsx`: password/PIN input with a SHOW/HIDE button (`aria-pressed`, keyboard-reachable, `type="button"` so it never submits the form).
- `SessionNotice.tsx`: reads `?expired=1` and shows "Your session expired. Please log in again."
- `ListState.tsx`: `ListSkeleton` (pulsing placeholder cards, respects reduced-motion) and `EmptyState` (title, hint, optional action).

1. **Session-expired message:** the 401 interceptor in `api/client.ts` now redirects to `<login path>?expired=1`; all five login pages render `<SessionNotice />` above the form.
2. **Show/hide PIN/password:** all five login pages (`Login`, `StudentLogin`, `ParentLogin`, `InstituteLogin`, `AdminLogin`) use `PasswordInput`. Only the login forms; signup, reset and Settings password fields still use plain inputs.
3. **Fee payment (`components/PayableFees.tsx`):** "Pay now" no longer opens Checkout straight away. It validates, then shows "Pay ₹X for <description>? Checkout opens next." with Confirm & pay / Cancel. Order creation and Checkout happen only after Confirm. Errors are now per fee row (`rowError`) instead of one error at the top. Editing the amount box cancels a pending confirmation. The success notice is still at the top of the list.
4. **Billing (`pages/Billing.tsx`):** "Switch at next renewal" now has its own busy key (`switch:<plan>`) and shows "Switching…". Before, it shared the plan key with "Upgrade now", so the wrong button could show busy.
5. **Loading and empty states:** each list now shows a skeleton until its first load finishes, then an `EmptyState` if empty. Wired into: `Dashboard` (classes, with a "+ Schedule a class" action), `StudentHome` (classes, tests), `ParentDashboard` (fees, tests), `ManageStudents` (roster), `InstituteStudents` (list, with a batch-specific empty message), `Payments` (fee list), `InstituteDashboard` (teachers). Load failures now end the skeleton instead of hanging; they show the empty state, except `InstituteStudents` which keeps its existing error message.

### Verified
`npx tsc --noEmit` clean; `npm run build` OK (356.4 KB JS, 107.0 KB gzip). Backend untouched, so the earlier 137 passing tests were not re-run.

### NOT verified
Nothing was clicked through in a browser or on a device. Specifically check: the SHOW/HIDE button position and padding in light and dark mode, the confirm row layout on a narrow phone screen (it wraps via `.row`), and a real fee payment end to end (Confirm, then Checkout, then verify). A Capacitor webview autofill may behave differently with the new wrapper `div` around password inputs.

### Not done / limits
- Signup, forgot-password and Settings password fields have no show/hide toggle.
- A list whose load fails (other than `InstituteStudents`) shows the "empty" message, not an error. A shared "could not load, retry" state would fix that.
- Remaining screens without skeletons: `Settings`, `MyProfile`, `CreateTest`, `MarkAttendance`, `InvoicePage`, `Receipt`, and the student attendance card (still plain "Loading…").
- The session-expired notice is not shown when the redirect target is `/` (role unknown).

### Still open (carried forward, unchanged, owner asked to keep these)
1. **Backend 3 + 1:** `/uploads` is a public static mount (locked-test PDFs fetchable by URL) and local disk is ephemeral. Move to S3/R2, ideally signed URLs.
2. **Backend 5 + 6:** parent PIN lockout and OTP send-cost abuse still need a check/fix.
3. **Real-device pass:** Razorpay test-mode retry (failing then succeeding test card in the same window), `Capacitor.isNativePlatform()` inside the Android wrapper, the TakeTest rewrite, the 401 redirect, and now the UI polish above.
4. **Deferred deep read** of `services/upgrades.py` / `services/subscriptions.py`.
5. **Owner decision:** `ENFORCEMENT_START` date (Backend 10).
Also still open from earlier: F4f iframe `sandbox`, F7 paise vs rupees, F10 `any` usage, route code-splitting, Backend 9 (tokens in localStorage, accepted for now).

### Addendum (UI polish, same day): preview file and new standing rule
- Added the standing rule for UI deliveries near the top of this file (zip + HANDOFF + standalone preview outside the zip).
- New `ui-polish-preview.html` (zip root and next to the zip): static, no server. Shows the session notice, SHOW/HIDE field, fee confirm flow with inline error, Billing busy labels, and loading/empty/data list states, with a dark-mode toggle. It reproduces the markup by hand, so it can drift from the React code; the real app is the source of truth.

## Follow-up session: Claude (dashboard redesign review + live-backend verification, 2026-11-01)

**Asked:** the owner had GPT redesign the dashboards (`Wandor-responsive-light-dark-implementation.zip`, notes in `IMPLEMENTATION_NOTES.md`). Review it, check whether the landing/home page or pre-login pages were changed by mistake, then make all four dashboards (teacher, student, parent, institute) work against the real backend.

### Review findings
- GPT changed only 6 files vs the previous zip: `components/Layout.tsx`, `index.css`, `pages/Dashboard.tsx`, `StudentHome.tsx`, `ParentDashboard.tsx`, `InstituteDashboard.tsx`. `Landing.tsx`, `RoleSelect.tsx`, `landing.css`, `main.tsx` were NOT touched, and `/` and `/enter` rendered pixel-identical (0.00%) before and after.
- BUT GPT appended ~140 lines of GLOBAL rules to `index.css` (tokens, `body`, `.card`, `button`, `input`, `h1/h2`, `.page`...). That restyled the login, signup, forgot-password and admin-login pages (3-9% of pixels, both themes): rounded corners, mixed-case "Wandor", different red, background gradient.
- GPT could not run a build; it type-checks and builds fine (`tsc` clean, `vite build` OK).

### Changed (frontend only; backend untouched)
- **CSS scoped:** the GPT block is now `body.dash ...` scoped (rewritten by script, same rules). `Layout.tsx` adds `dash` to `<body>` in a `useLayoutEffect` and removes it on unmount. Result: all 36 public-page screenshots (9 pages x desktop/phone x light/dark) are pixel-identical to the pre-redesign build. Any NEW page that should get the dashboard look must render inside `<Layout>`; pages that do not use Layout (e.g. Receipt/Invoice if they bypass it) keep the old look.
- **Parent dashboard:** the hero greeted the parent by the CHILD's first name. Now "Welcome back." with "How <child> is doing..." and a chip "<child> - <batch>".
- **Teacher dashboard:** "Good morning." was hard-coded; now morning/afternoon/evening by local time (`greeting()` in `Dashboard.tsx`).
- **Layout:** removed the sidebar "Need a hand? We're here to help." box (it looked clickable and did nothing; no support contact exists yet to link it to).
- **Student dashboard:** removed the duplicate Attendance section (the stat card already shows it); the Fees and My results headings now use the same eyebrow style as the other sections.
- **Fee row (`PayableFees.tsx`):** the part-payment placeholder "Amount (max N)" was cut off in the narrow field; it is now "Amount" with the maximum in `aria-label`/`title`.
- **Institute hero chip:** plan name is capitalised ("Pro plan").

### Verified against the REAL backend (not mocks)
Local FastAPI + SQLite (`uvicorn app.main:app`), seeded through the real API (teacher, student, parent PIN, batch, 2 classes, a fee, an MCQ test; institute with a batch and a teacher), app served from the production build, driven by headless Chromium (Playwright). All of these passed with zero console errors and no 4xx/5xx from the API (apart from the expected duplicate-batch 400):
- **Teacher:** login, dashboard stats from real data, cancel a class (prompt reason), dark-mode toggle, sidebar to Students / Tests / Attendance / Fees, roster shows the student, fee shows on Fees, schedule a class through the form and see it on the dashboard (stat 2 -> 3), logout back to landing, mobile layout (bottom tabs shown, sidebar hidden).
- **Student:** login, stats, class/test/fee listed, take the MCQ test and submit, result shows under My results, theme toggle.
- **Parent:** login with the parent PIN, correct greeting, fee and the student's submitted test score visible.
- **Institute:** login, hero shows the institute name and plan, add batch, add teacher (stat updates), assign batches, students page loads.
- No horizontal overflow at 320 / 390 / 768 / 1280 px on any of the four dashboards.

### NOT verified / limits
- **Online fee payment end to end:** Razorpay is not configured locally, so the student/parent fee rows showed "Pay the teacher directly". The Confirm-then-Checkout flow from the UI polish session is still unverified with a real test-mode payment (open item 3 below).
- Attendance: pages load, but marking attendance and seeing the percentage rise on the student/parent cards was not clicked through (parent card showed 0 of 0 in the seed).
- Billing, Settings, My profile, Payments forms, CreateTest submit, AdminDashboard: inherit the new look through Layout but were not restyle-checked page by page.
- The Android/Capacitor wrapper and real phones were not tested; phone checks were a 390 px browser viewport.
- Backend tests (`pytest`) were not re-run because no backend code changed.
- Institute hero chip shows "Pro plan" for a trial too (the API reports the plan, not trial state).

### Preview
`dashboards-preview.html` (zip root and next to the zip): static snapshots of the four real dashboards rendered against the live backend, with Light/Dark and Desktop/Tablet/Phone switches. Not clickable. Rebuild with the same approach (log in with Playwright, snapshot `document.body.innerHTML`, inline the built CSS and latin fonts) when the UI changes.

### Still open (carried forward unchanged)
1. **Backend 3 + 1:** `/uploads` is a public static mount (locked-test PDFs fetchable by URL) and local disk is ephemeral. Move to S3/R2, ideally signed URLs.
2. **Backend 5 + 6:** parent PIN lockout and OTP send-cost abuse still need a check/fix.
3. **Real-device pass:** Razorpay test-mode retry and the new fee confirm flow, `Capacitor.isNativePlatform()` in the Android wrapper, the TakeTest rewrite, the 401 redirect.
4. **Deferred deep read** of `services/upgrades.py` / `services/subscriptions.py`.
5. **Owner decision:** `ENFORCEMENT_START` date (Backend 10).
Also still open: F4f iframe `sandbox`, F7 paise vs rupees, F10 `any` usage, route code-splitting, Backend 9 (tokens in localStorage, accepted for now), a shared "could not load, retry" state for lists.

## Follow-up session: Claude (teacher dashboard redesign integrated, 2026-11-01)

**Asked:** the owner designed `Wandor-Teacher-Dashboard.html` (standalone prototype, light + dark, illustrative data) and asked for it to be integrated into the React app WITHOUT replacing existing functionality.

### Changed (frontend only; backend untouched)
- **`pages/Dashboard.tsx` (teacher home) rewritten to the new layout, with REAL data:** hero (greets by the teacher's first name via `getMyProfile`, falls back to "Teacher"), 4 metric cards, "Next class" card, Quick Actions, Today's Timetable, Class Performance chart, Recent Activity, then the original "All classes" list.
  - Total Classes = `listClasses().length`; Total Students = `listStudents().length`; Pending Fees = sum of unpaid `amount_due - amount_paid` from `listFeeRecords`; Attendance = present/total across all batches from `batchAttendanceAnalytics` (one call per batch; batches with no marked classes are skipped). Any figure whose call fails shows "-", never a made-up number.
  - Next class = first `scheduled` class whose end time has not passed; button goes to `/attendance`. Timetable = today's classes with Live/Upcoming/Later/Completed/Cancelled. Chart = attendance % per batch (max 6). Activity = the 4 most recent completed/cancelled classes.
  - **Existing functionality kept:** the full class list with status badge and Cancel (reason prompt) is still there under "All classes"; the hero keeps "+ Schedule a class".
- **Shell (`components/Layout.tsx`, all four roles):** line icons on sidebar links and bottom tabs (`components/icons.tsx`, label -> icon map `NAV_ICON`), red gradient active pill, sidebar tagline now "Teach. Inspire. Grow." Links, roles, theme toggle, logout, settings unchanged.
- **New `components/teacher-dash.css`:** all scoped to `body.dash` (public pages unaffected); content classes prefixed `td-`; tokens `--td-*` with dark values under `[data-theme="dark"]`. Imported by Layout and Dashboard.
- **Fonts:** added npm packages `@fontsource/dm-sans` and `@fontsource/playfair-display` (imported in `main.tsx`) instead of the prototype's Google Fonts `@import`, so they work offline and in the Capacitor wrapper. `package.json` / `package-lock.json` changed; run `npm ci`.

### NOT taken from the prototype (no backend/feature behind it)
Notifications bell, "Upload Notes" quick action (replaced by "Students") and Notes/Performance nav entries, top-bar profile chip, "Contact support" box, trend arrows. The sidebar already has the theme toggle, so no top bar was added.

### Verified
`npx tsc --noEmit` clean; `npm run build` OK (372.7 KB JS, 111.4 KB gzip). Driven in headless Chromium against the REAL backend (local FastAPI + SQLite seeded through the API: 1 teacher, 2 batches, 4 students, 4 classes, attendance, fees): login, all four metrics correct (4 / 4 / 50% / Rs 10,000), next class, timetable, batch bars, cancel a class (activity updates), all four quick actions navigate, sidebar icons, dark mode, no horizontal overflow at 390 / 768 / 1024 / 1280 px, zero console errors, zero 4xx/5xx from the API. Backend tests not re-run (no backend change).

### NOT verified
- Student, parent and institute dashboards and other teacher pages were not re-checked in a browser after the sidebar/bottom-tab icon change (type-checked and built only).
- Not on a real phone or the Capacitor wrapper. Not with large data (many batches = many analytics calls; add a bulk endpoint if a teacher has dozens).
- Preview embeds latin font subsets only.

### Preview
`ui-teacher-dashboard-preview.html` (zip root and next to the zip): static snapshot of the real dashboard (demo data) with Desktop/Tablet/Phone and Light/Dark switches. Not clickable.

### Still open (carried forward unchanged)
1. Backend 3 + 1: `/uploads` public static mount and ephemeral local disk; move to S3/R2.
2. Backend 5 + 6: parent PIN lockout and OTP send-cost abuse.
3. Real-device pass: Razorpay test-mode retry and fee confirm flow, `Capacitor.isNativePlatform()`, TakeTest rewrite, 401 redirect, and this dashboard.
4. Deferred deep read of `services/upgrades.py` / `services/subscriptions.py`.
5. Owner decision: `ENFORCEMENT_START` date.
Also: F4f iframe sandbox, F7 paise vs rupees, F10 `any`, route code-splitting, Backend 9, shared "could not load, retry" list state.

## Follow-up session: Claude (teacher dashboard: live data + per-student details, 2026-11-01)

**Asked (owner):** (1) show each teacher's own name, never a fixed name; (2) greeting must follow the real time (morning / afternoon / evening); (3) class and student counts must be the real numbers and change when they change; (4) move Attendance % and Pending fees OUT of the dashboard into the Students tab, as per-student details (attendance, performance, pending fees); (5) the Next-class card must show the real next class, its name, time and date; (6) everything else keeps working.

### Changed
**Dashboard (`pages/Dashboard.tsx`)**
- Name = the teacher's profile name (`getMyProfile().name`, full name as entered in Settings; falls back to "Teacher" only if the call fails). Nothing is hard-coded. A rename in Settings shows up on the next refresh.
- Greeting from the clock (`greeting(now)`: before 12 morning, before 17 afternoon, else evening). `now` ticks every 30 s.
- Live data: classes, students and profile are re-fetched on mount, every 30 s, and when the tab/window regains focus.
- Metric cards are now Total Classes, Total Students, Classes Today, Upcoming (all from `GET /classes` and `GET /students`). The Attendance and Pending fees cards and their API calls were removed.
- The batch-attendance chart became "Students by Batch" (student counts from the roster).
- Next-class card: first `scheduled` class that has not ended; shows subject, batch, full date with year, start - end time, and "in 18 min" / "Class in progress"; "Take attendance" button.
**Students page (`pages/ManageStudents.tsx`, new `components/StudentDetail.tsx`)**
- Each roster row has "View details", opening a panel with: Attendance (%, present of total, bar, "below 75%" note), Performance (average % and the student's submitted tests with score/max, "awaiting grade" for ungraded, tab-leave count) and Fees (pending total, each fee with due date, paid of due, Paid/Partial/Due/Overdue). The row also shows a red "Rs X pending" badge. Existing row actions (parent PIN, reset PIN, delete) and the batch analytics block are unchanged.
**Backend (one new endpoint)**
- `GET /students/{id}/tests` (teacher): the student's SUBMITTED test attempts, scoped with `owner_scope` (another teacher's/institute's student gives 404). New client fn `studentTests()`. Test: `tests/test_review_fixes.py::test_teacher_can_read_a_students_test_results_but_only_for_their_own_students`.

### Verified
`tsc` clean; `vite build` OK; full backend suite 138 passed (137 + 1 new). Headless Chromium against the real backend (seeded SQLite): greeting with the browser clock faked to 09:00 / 14:00 / 20:30 IST gave morning / afternoon / evening; name showed "Aarav Mehta", then after `PATCH /auth/me` to "Priya Nair" and a window focus it showed "Priya Nair"; counts went 4/4 to 5/5 after adding a student and a class through the API, with "Classes Today" and "Upcoming" updating; next class showed "English - Class 12 A, Sunday 1 November 2026, 12:36 PM - 1:36 PM, in 20 min"; Students page: Riya Shah showed 100% attendance, 80% average (8/10 on "Unit 1 Kinematics"), Rs 1,500 pending (Rs 1,000 of Rs 2,500 paid, Partial); zero console errors, zero 4xx/5xx.

### NOT verified / limits
- Not on a real phone or in the Capacitor wrapper. Student/parent/institute pages were not re-clicked.
- The roster's "N% attendance" badge shows 0% for a student with no classes marked yet (older behaviour); the detail panel says "No classes marked" correctly.
- Performance averages count only attempts that already have a score; document-test attempts awaiting grading show "awaiting grade".
- Fee amounts on the Students page come from `GET /payments/records` (all of the teacher's records, loaded once per page load).
- The preview file shows the dashboard only, not the Students detail panel.

### Still open (carried forward unchanged)
1. Backend 3 + 1: `/uploads` public static mount and ephemeral local disk; move to S3/R2.
2. Backend 5 + 6: parent PIN lockout and OTP send-cost abuse.
3. Real-device pass (Razorpay retry + fee confirm, `Capacitor.isNativePlatform()`, TakeTest, 401 redirect, this dashboard and student panel).
4. Deferred deep read of `services/upgrades.py` / `services/subscriptions.py`.
5. Owner decision: `ENFORCEMENT_START` date.
Also: F4f iframe sandbox, F7 paise vs rupees, F10 `any`, route code-splitting, Backend 9, shared "could not load, retry" list state.

## Follow-up session: Claude (student dashboard integrated, 2026-11-01)

**Asked:** integrate the owner's `Wandor-Student-Dashboard.html` prototype into `/home` with the design UNCHANGED and every feature working on real data, the same way as the teacher dashboard. Frontend only; no backend change.

### Changed
- **`pages/StudentHome.tsx` rewritten to the prototype layout**, new `components/student-dash.css` (classes `st-*`; hero, next-class card, panels and activity reuse the `td-*` styles from `teacher-dash.css`, which are identical in the design). All scoped to `body.dash`.
  - Hero: "Hello, <name>!" with the student's real name (`getMyStudentProfile`), fallback "Student". Nothing hard-coded.
  - Metrics (all real): Attendance % (`/attendance/me/summary`, "-" until a class is marked), Tests Completed (submitted attempts), Average Score (mean of graded attempts), Fees Due (sum of unpaid balances from `/payments/my-fees`; the button shows "Pay Now" when online payment is configured, else "Details", and jumps to the fees list).
  - Next class: first scheduled, not-yet-ended class from `/classes/my`: subject, batch, full date with year, start - end, "in 40 min" / "Class in progress". The prototype's "Main Hall" location is NOT shown (no location data exists). Its button is "View timetable".
  - Upcoming Tests: available tests the student has not submitted yet (max 3), each links to `/test/:id`. The prototype's date tile is replaced by a duration tile ("MIN 60") because tests have no scheduled date. "View All" scrolls to the full list.
  - Your Performance: donut = average %, bars = the 3 most recent graded tests (prototype's subject names do not exist in the data, so test titles are used).
  - Recent Activity: latest of test submissions/scores, fee payments and completed classes, with real times.
  - "Aim Higher!" card kept; its "Explore Resources" button became "Take a test" (no resources feature exists).
  - Everything the page did before is kept below the prototype sections: full classes list, fees with the existing `PayableFees` (pay / part-pay / receipts), full tests list (Take test), My results.
  - Live: everything re-fetches on mount, every 30 s and on window focus; clock-based labels tick.
- **`components/Layout.tsx` (student role only):** sidebar = Home, My Classes, Tests & Assignments, Results, Fees & Payments, Profile (+ Settings, Log out as before); entries are `#anchors` on `/home` (matched on pathname + hash for the active state; `StudentHome` scrolls to the hash). Bottom tabs = Home, Classes, Results, More (settings) as in the prototype. Tagline "Learn. Achieve. Grow." Other roles unchanged. Icons added in `components/icons.tsx`.
- NOT taken from the prototype (no feature behind it): notifications bell ("all caught up" toast), top-bar profile chip, "Need Help? Contact Support" box, trend arrows.

### Verified
`tsc` clean; `vite build` OK. Headless Chromium against the REAL backend (SQLite seeded through the API): student login; name "Riya Shah"; metrics 100% / 1 test / 80% / Rs 1,500 matching the data; next class showed the real class and time; Upcoming Tests listed only the unattempted test for the student's own batch (a different batch's test was hidden); sidebar anchors scroll and highlight (Results, Fees & Payments); a test the teacher added appeared on the student's page after a window focus; opening it, answering and submitting worked and the metrics became Tests Completed 2 / Average 40% with a new activity line; zero console errors, zero 4xx/5xx; no horizontal overflow at 390 / 768 / 1024 / 1280 px; light and dark; phone shows the 4 prototype tabs.
Backend tests were not re-run (no backend change since the 138-pass run).

### NOT verified / limits
- Not on a real phone or the Capacitor wrapper; the online Pay Now -> Razorpay Checkout path was not exercised (no Razorpay keys locally; the button showed "Details" and the list said "Pay the teacher directly").
- Parent and institute dashboards were not re-clicked after the Layout change (type-checked/built only).
- Average Score counts only attempts that already have a score; document tests awaiting grading are excluded.

### Preview
`ui-student-dashboard-preview.html` (zip root and next to the zip): static snapshot with Desktop/Tablet/Phone and Light/Dark switches. Not clickable.

### Still open (carried forward unchanged)
1. Backend 3 + 1: `/uploads` public static mount and ephemeral local disk; move to S3/R2.
2. Backend 5 + 6: parent PIN lockout and OTP send-cost abuse.
3. Real-device pass (Razorpay retry + fee confirm, `Capacitor.isNativePlatform()`, TakeTest, 401 redirect, the teacher and student dashboards).
4. Deferred deep read of `services/upgrades.py` / `services/subscriptions.py`.
5. Owner decision: `ENFORCEMENT_START` date.
Also: F4f iframe sandbox, F7 paise vs rupees, F10 `any`, route code-splitting, Backend 9, shared "could not load, retry" list state, teacher roster badge shows 0% for students with no classes marked.

## Follow-up session: Claude (parent dashboard integrated, 2026-11-01)

**Asked:** integrate the owner's `Wandor-Parent-Dashboard.html` prototype into `/parent`, design unchanged, every feature working on real data, same approach as teacher and student. Frontend only; no backend change.

### Changed
- **`pages/ParentDashboard.tsx` rewritten to the prototype layout**, new `components/parent-dash.css` (classes `pr-*`; reuses `td-*` hero/panel styles and `st-*` metric cards/donut/score lines). All scoped to `body.dash`.
  - Hero "Every step forward starts together." with a child card (initials, real name, real batch). The prototype's child dropdown is NOT shown: a parent account is tied to one child.
  - Metrics (all real): Attendance % (`/parents/attendance`, "-" until a class is marked), Academic average (mean of graded tests), Tests completed (submitted), Fee status ("No fees" / "Rs X due" / "Paid", with next due date).
  - Attendance overview: donut plus Present / Absent class counts (the prototype's "Late" and the 6-month bar chart are not shown: no data exists for them).
  - Academic performance: ring = average, bars = the 3 most recent graded tests (the prototype's Physics/Chemistry/Maths subjects do not exist in the data, so test titles are used), plus a "Strongest / Needs focus" line when 2+ tests are graded.
  - "Needs your attention" is computed from real data: overdue fees, fees due within 7 days, attendance below 75%, tests awaiting grading, flagged tests. Says "Nothing needs your attention right now." when empty.
  - Recent test results table (3 newest, status Excellent >=80 / Good >=60 / Needs focus / Awaiting grading).
  - Fees & payments summary (all paid / N pending, total due or last payment, next due). Quick actions are real links: View attendance, Test scores, Pay fees, Settings.
  - Live: everything re-fetches on mount, every 30 s and on window focus.
  - **Existing functionality kept below the design:** the full fee list with the existing `PayableFees` (pay, part-pay with confirm step, receipts) and the full test-scores table with the flagged badge.
- **`components/Layout.tsx` (parent role only):** sidebar = Overview, Attendance, Academic Performance, Tests & Results, Fees & Payments (+ Settings, Log out); they are `#anchors` on `/parent`, matched on pathname + hash like the student ones (`ParentDashboard` scrolls to the hash). Phone bottom tabs = Overview, Progress, Fees, More. Sidebar tagline "Together. For their bright future." Teacher/student/institute unchanged. Icons added in `components/icons.tsx`.
- **NOT taken from the prototype (no feature or data behind it):** child switcher, notifications bell, top-bar profile chip and "Good morning, Mrs. Sharma" (parent accounts have no name), "Need help? Contact institute support", Institute updates/announcements, Message teacher, Request PTM, Download report, trend arrows, hero stamp.

### Verified
`tsc` clean; `vite build` OK (393.9 KB JS, 117.3 KB gzip). Headless Chromium against the REAL backend (local FastAPI + SQLite seeded through the API: parent PIN, 4 past classes with attendance 3 present / 1 absent, an overdue fee plus an upcoming fee, a student who submitted the MCQ test with 1 of 2 correct): metrics 75% / 50% / 1 / "Rs 2,300 due"; child card "Riya Sen / Class 10 A"; Present 3 classes, Absent 1 class; attention list showed the overdue fee and the fee due in 5 days; test row "Algebra unit test 1/2 Needs focus"; sidebar anchors scroll and highlight; full fee list and test table present; dark mode; phone shows the 4 tabs; no horizontal overflow at 320 / 390 / 768 / 1024 / 1280 px; zero console errors; zero 4xx/5xx from the API. One bug found and fixed during testing: the performance panel overflowed by 13 px at 768 px; the 2-column layout now collapses to 1 column at 920 px and below.
Backend tests were not re-run (no backend change since the 138-pass run).

### NOT verified / limits
- Not on a real phone or the Capacitor wrapper. The online Pay -> Razorpay Checkout path was not exercised (no Razorpay keys locally; rows showed "Pay the teacher directly").
- A parent sees only the one child linked to the login; multi-child support (the prototype's dropdown) would need a backend change.
- Institute dashboard still has the previous (GPT-era) look and still shows the teacher tagline "Teach. Inspire. Grow.". It is the remaining dashboard to redesign.
- Average and "Strongest / Needs focus" count only graded attempts; document tests awaiting grading are excluded.

### Preview
`ui-parent-dashboard-preview.html` (zip root and next to the zip): static snapshot of the real parent dashboard (demo data) with Light/Dark and Desktop/Tablet/Phone switches. Not clickable.

### Still open (carried forward unchanged)
1. Backend 3 + 1: `/uploads` public static mount and ephemeral local disk; move to S3/R2.
2. Backend 5 + 6: parent PIN lockout and OTP send-cost abuse.
3. Real-device pass (Razorpay retry + fee confirm, `Capacitor.isNativePlatform()`, TakeTest, 401 redirect, teacher / student / parent dashboards).
4. Deferred deep read of `services/upgrades.py` / `services/subscriptions.py`.
5. Owner decision: `ENFORCEMENT_START` date.
Also: F4f iframe sandbox, F7 paise vs rupees, F10 `any`, route code-splitting, Backend 9, shared "could not load, retry" list state, teacher roster badge shows 0% for students with no classes marked, institute dashboard redesign.

## Follow-up session: Claude (parent dashboard: announcements, message teacher, request PTM, download report, 2026-11-03)

**Asked:** add back the four parent-dashboard features that were left out (announcements, message teacher, request PTM, download child report) and connect them to the teacher dashboard so the teacher actually sees what a parent does.

### Changed - backend (new migration 0020; run `alembic upgrade head` on Supabase)
- **Two new tables** (`models.py`, `alembic/versions/0020_parent_communication.py`): `announcements` (teacher -> parents, optional `batch_id`; NULL = all batches) and `parent_requests` (parent -> teacher: `kind` message|ptm, `subject`, `body`, `preferred_time`, `status` new|seen|resolved, `reply`, `replied_at`). `parent_requests.institute_id/teacher_id` are COPIED from the student at send time so the teacher side reuses `owner_scope()` unchanged.
- **Teacher routes, new `routers/communications.py`:** `POST/GET /announcements`, `DELETE /announcements/{id}`, `GET /parent-requests?status=new|seen|resolved|open`, `PATCH /parent-requests/{id}` (`status` and/or `reply`; a reply closes it as resolved unless a status is given). All use `owner_scope`, so an institute's teachers share one inbox and an independent teacher sees only their own students' parents. Announcement `batch_id` must be in the teacher's own scope (404 otherwise).
- **Parent routes in `routers/parents.py`:** `GET /parents/announcements` (institute/teacher scope via `student_test_scope`, plus all-batch notices and the child's own batch only), `GET /parents/requests` (own history with status and reply), `POST /parents/requests` (rate limit 3/min via new `RATE_LIMIT_PARENT_REQUEST_PER_MIN`; max 10 unresolved per child; a PTM needs `preferred_time`), `GET /parents/report` (PDF).
- **Report PDF:** new `services/report.py` using **reportlab** (added to `requirements.txt`, redeploy must `pip install -r`). Contents: child, batch, attendance, submitted tests with average, fees. `Content-Disposition` is now in the CORS `expose_headers` so the browser gets the real filename.
- **Cleanup rules:** deleting a student deletes their `parent_requests`; deleting a teacher nulls their `teacher_id`/`replied_by_teacher_id` on both tables; deleting a batch deletes that batch's announcements (so they never turn into all-batch notices).
- **Tests:** new `tests/test_parent_communication.py` (9 tests: batch targeting, cross-teacher isolation, institute-shared inbox, reply round trip, validation/limits/roles, student delete, PDF). `tests/test_migration_0019.py` adjusted: it builds the DB from the models, so it now drops the two 0020 tables in its "pre-0019" state and expects head `0020`.

### Changed - frontend
- `api/client.ts`: parent and teacher calls for all of the above, `downloadChildReport()` (authenticated blob download).
- **`ParentDashboard.tsx`:** Announcements panel (3 newest, "Show all"), "Contact the teacher" panel (Message / Request PTM tabs, validation, success/error text) with the parent's own sent list showing Sent / Seen by teacher / Answered plus the teacher's reply, quick actions now: View attendance, Test scores, Pay fees, Message teacher, Request PTM, Download report. Refreshes every 30 s and on focus like the rest. Sidebar gains Announcements and Contact Teacher; phone tabs: Overview, Progress, Fees, Contact, More.
- **Teacher home (`Dashboard.tsx` + new `components/ParentInbox.tsx`):** a red "N new parent requests" strip at the top that links to the inbox, a "Parent messages" panel (message / PTM chip, student, batch, time, Reply, Mark seen, Resolve, "Show resolved"), and an Announcements composer (title, text, All batches or one batch) with the recent list and Delete. Refreshes with the dashboard's 30 s poll. Styles in `teacher-dash.css` (`td-inbox`, `td-req`, ...) and `parent-dash.css` (`pr-comm`, `pr-ann`, `pr-req`).

### Verified
Backend: 147 tests pass (was 138 + earlier additions; includes the 9 new and the migration test). `tsc` clean; `vite build` OK (407 KB JS, 121 KB gzip). Headless Chromium against a live local FastAPI + SQLite: teacher posted an all-batch and a Class 10A announcement; the 10A parent saw both, a 9B parent saw only the all-batch one; the parent sent a message and a PTM request; the teacher strip said "2 new parent requests, 1 PTM", the inbox listed both; the teacher replied to the PTM and marked the message seen, the strip disappeared; the parent then saw "Answered" with the reply and "Seen by teacher"; deleting the announcement removed it from the parent page; the report downloaded as `progress-report-Aarav-Sharma.pdf`, text checked (75% attendance, 72% test average, Rs 2,300 due); no horizontal overflow at 320 / 390 / 768 / 1280 px on either dashboard; zero console errors; zero 4xx/5xx.

### NOT verified / limits
- Notifications are in-app only: the teacher sees a request when they open their dashboard (and it refreshes every 30 s); no WhatsApp/SMS is sent to the teacher, and parents get no push when a reply arrives. The existing WhatsApp service could be wired in.
- Not tried on a real phone or the Capacitor wrapper. The PDF download uses a blob + anchor click, which may behave differently inside the Android WebView (needs the real-device pass, item 3 below).
- Migration 0020 was tested on SQLite only (not run against Postgres/Supabase); like earlier ones, run `alembic upgrade head` there and check.
- A student does not see announcements on their own dashboard (only parents do). Announcements cannot be edited, only deleted. The institute-admin login cannot post announcements (teachers only).
- Rate limit is in process memory like the others (see `ratelimit.py`).

### Still open (carried forward unchanged)
1. Backend 3 + 1: `/uploads` public static mount and ephemeral local disk; move to S3/R2.
2. Backend 5 + 6: parent PIN lockout and OTP send-cost abuse.
3. Real-device pass (Razorpay retry + fee confirm, `Capacitor.isNativePlatform()`, TakeTest, 401 redirect, teacher / student / parent dashboards, the PDF download).
4. Deferred deep read of `services/upgrades.py` / `services/subscriptions.py`.
5. Owner decision: `ENFORCEMENT_START` date.
Also: (institute dashboard redesign: DONE, see the last section), F4f iframe sandbox, F7 paise vs rupees, F10 `any`, route code-splitting, Backend 9, shared "could not load, retry" list state, teacher roster badge shows 0% for students with no classes marked.

## Follow-up session: Claude (late attendance + monthly attendance chart, 2026-11-03)

**Asked:** add back the prototype's "Late" attendance and the monthly bar chart on the parent dashboard.

**Design decision:** "Late" needed real data, so attendance now has a third mark. `attendance_records.late` (bool, default false) means present but arrived late, and is only valid together with `present = true`. A late student still counts as present everywhere (all attendance %, teacher analytics, student views), so no existing number changes.

### Changed - backend (migration 0021: run `alembic upgrade head`)
- `models.py` + `alembic/versions/0021_attendance_late.py`: `late BOOLEAN NOT NULL DEFAULT false`; existing rows become on-time.
- `schemas.py`: `AttendanceMarkOne.late` (422 if late without present), `AttendanceOut.late`, `AttendanceSummary.late_count`, new `AttendanceMonth`.
- `routers/attendance.py`: `/attendance/mark` stores `late` (re-marking absent or plain present clears it; the absent-parent WhatsApp alert logic is unchanged); `_summary_for` returns `late_count`; new `_monthly_for(db, student_id, months)` = on_time / late / absent per calendar month in the display time zone (`DISPLAY_TIMEZONE`, default Asia/Kolkata), oldest first, empty months kept, cancelled classes excluded.
- `routers/parents.py`: new `GET /parents/attendance/monthly?months=6` (1..12). The report PDF now says "N of them late" and adds a month-by-month table.
- Tests: 3 new in `tests/test_parent_communication.py` (late counts as present + monthly totals, late-needs-present and re-mark clears late, monthly scoped to the child + `months` validation). `tests/test_migration_0019.py` drops the 0021 column in its pre-0019 state and expects head `0021`.

### Changed - frontend
- `pages/MarkAttendance.tsx` (teacher): each student now has a Present / Late / Absent selector (default Present, or the saved value when re-opening a class) plus a "Mark all present" button; saves `present` + `late`. Styles `att-seg`/`att-opt` in `teacher-dash.css`.
- `pages/ParentDashboard.tsx`: attendance panel legend is now Present (on time) / Late / Absent; below the donut a "Monthly attendance" stacked bar chart (last 6 months; green on time, amber late, red absent; each bar has a hover title and the chart has an aria summary). Hidden until at least one class is marked. Refreshes with the 30 s poll. Styles in `parent-dash.css`.

### Verified
Backend: 150 tests pass. `tsc` clean; `vite build` OK. Headless Chromium on a live local backend seeded with 9 marked classes over 5 months (2 late): legend 5 / 2 / 2, six bars with the right stacks; the teacher marked a new class Late in the UI, it persisted after reload, and the parent page then showed Late 3, 80%; "Mark all present" works; no horizontal overflow at 320 / 390 / 768 / 1280 px on the parent page and the teacher marking page; zero console errors; zero 4xx/5xx.

### NOT verified / limits
- Migration 0021 only tested on SQLite (run it on Supabase and check).
- Late is not shown to students (their own dashboard) or in the teacher's per-student detail yet; both still show the same present % as before. The parent WhatsApp alert still fires for absent only, not for late.
- Months are grouped by the class start time in `DISPLAY_TIMEZONE`.
- Real phone / Capacitor wrapper still not tried.

### Still open (carried forward unchanged)
1. Backend 3 + 1: `/uploads` public static mount and ephemeral local disk; move to S3/R2.
2. Backend 5 + 6: parent PIN lockout and OTP send-cost abuse.
3. Real-device pass (Razorpay retry + fee confirm, `Capacitor.isNativePlatform()`, TakeTest, 401 redirect, teacher / student / parent dashboards, the PDF download).
4. Deferred deep read of `services/upgrades.py` / `services/subscriptions.py`.
5. Owner decision: `ENFORCEMENT_START` date.
Also: (institute dashboard redesign: DONE, see the last section), F4f iframe sandbox, F7 paise vs rupees, F10 `any`, route code-splitting, Backend 9, shared "could not load, retry" list state, teacher roster badge shows 0% for students with no classes marked.

## Follow-up session: Claude (institute dashboard integrated, 2026-11-03)

**Asked:** the owner's HTML prototype `Wandor-Institute-Dashboard.html` (Sunrise Coaching Institute, 4 metric cards, performance chart, upcoming classes, recent activity, batch donut, quick actions) integrated as the real institute-admin home, on live data like the teacher/student/parent dashboards.

### Changed - backend (no migration, no new tables)
- **`GET /institute/overview`** (`routers/institute.py`, schemas `InstituteOverview`, `OverviewClass/Month/Batch/Activity` in `schemas.py`). Institute-admin only, everything scoped to `institute.id`:
  - counts: students, teachers, batches;
  - `fees_collected_ytd_paise` = paid `FeePayment` rows since 1 Jan (display time zone) MINUS `refunded_paise`; `fees_pending_paise` = unpaid `FeeRecord` balances; `overdue_fees` = unpaid with a past due date;
  - `upcoming_classes`: next 4 `scheduled` classes whose end is still ahead, soonest first, `is_live` when running now (cancelled never listed);
  - `trend`: last 6 calendar months (display zone), `attendance_pct` (present incl. late / marked, cancelled classes excluded) and `test_avg_pct` (average of submitted+scored attempts). A month with no data is `null`, never 0;
  - `batch_breakdown`: top 5 batches by student count + `unassigned_students`;
  - `recent_activity`: newest 6 of new students (`created_at` set), paid fee payments, announcements, attendance marked.
- **Tests:** new `tests/test_institute_overview.py` (4): role guard, empty institute is all zero/null, counts + fees + classes + trend + isolation from a second institute, refunds reduce "collected". Full suite: **154 passed** on SQLite (was 150).

### Changed - frontend
- `api/client.ts`: `getInstituteOverview()` + types.
- **New `components/InstituteOverview.tsx`** (+ `components/institute-dash.css`; everything else reuses the teacher-dashboard `td-*` styles): hero, 4 metric cards (Students, Teachers, Batches, Fees collected YTD with "pending / overdue" line), SVG performance chart (attendance % and average test %, gaps for empty months, aria summary), upcoming classes, recent activity, students-by-batch bars, quick actions (Add Student -> `/institute/students`, Add Teacher / Create Batch -> anchors, Plan & Billing -> `/billing`). Refreshes every 60 s and on focus; a failed refresh keeps the old numbers and shows a one-line notice.
- **`pages/InstituteDashboard.tsx`:** the old hero + 3 stat cards are replaced by the overview; the existing management sections (workspace name, batches, add teacher, teachers list) are unchanged below it and gained ids `profile`, `batches`, `add-teacher`, `teachers`; hash scrolling added.
- **`components/Layout.tsx`:** institute nav is now Overview, Students, Teachers (#teachers), Batches (#batches), Billing; hash entries are matched on pathname + hash like student/parent; the disabled "Analytics" tab and the duplicate "Institute" entry are gone; institute sidebar tagline. Icons: `Batches`, `Billing` added.

### Verified
Backend 154 pass. `tsc` clean, `vite build` OK (418 KB JS, 123 KB gzip). Headless Chromium against a live local FastAPI (SQLite) seeded with 14 students, 3 teachers, 4 batches, 5 paid fees (Rs 75,000), 3 unpaid (Rs 45,000, 1 overdue), 15 marked classes over 5 months, 1 live + 3 upcoming classes, 1 notice: cards read 14 / 3 / 4 / Rs 75K (Rs 45K pending, 1 overdue) = the seeded figures; live class badged Live; activity merged correctly; chart shows 5 months with the current month blank; sidebar Teachers/Batches scroll to their sections and highlight, Overview scrolls to top, Students navigates; light and dark; no horizontal overflow at 320 / 390 / 768 / 1360 px (one overflow at 320 px was found and fixed: the fees "pending" line); zero console errors; zero 4xx/5xx. A second, empty institute shows 0s and the four empty-state messages. Preview: `ui-institute-dashboard-preview.html` (opens by double-click, no server; buttons toggle dark mode and a brand-new institute; verified to make zero network requests).

### NOT taken from the prototype (no backend / feature behind it - nothing was faked)
- Nav pages Attendance, Fees & Finance, Analytics, Notices, Reports (no institute-level screens or endpoints exist; teachers own attendance/fees/notices). Add them as real features before adding nav entries.
- "+4% vs last month" deltas and sparklines (no history is stored for headcounts), the institute switcher, the notification bell, the sidebar plan-expiry card, and the JEE / NEET / Foundation split (batches have no course category; the panel shows students per batch instead).
- Add Student / Add Teacher / Create Batch / Send Notice modals: the existing working forms are reused. Institute admins still cannot post announcements (teachers only).
- Owner name in the greeting: the API has no owner name, so the hero greets the institute by name.

### NOT verified / limits
- `/institute/overview` was run on SQLite only (GROUP BY / MAX joins are standard SQL, but run the suite on Postgres with `TEST_DATABASE_URL`).
- It loads every attendance and graded-attempt row of the institute into Python to bucket months (same limit as the admin stats). Fine for a few thousand rows; move the bucketing into SQL if an institute gets large. Each open dashboard polls it every 60 s.
- Not tried on a real phone / the Capacitor wrapper.
- `IMPLEMENTATION_NOTES.md` is from the first redesign and is stale (it says the build was never verified); this file is the source of truth.

### Still open (carried forward unchanged)
1. Backend 3 + 1: `/uploads` public static mount and ephemeral local disk; move to S3/R2.
2. Backend 5 + 6: parent PIN lockout and OTP send-cost abuse.
3. Real-device pass (Razorpay retry + fee confirm, `Capacitor.isNativePlatform()`, TakeTest, 401 redirect, all four dashboards, the PDF download).
4. Deferred deep read of `services/upgrades.py` / `services/subscriptions.py`.
5. Owner decision: `ENFORCEMENT_START` date. Also still unrun on Supabase: migrations 0020 and 0021.
Also: F4f iframe sandbox, F7 paise vs rupees, F10 `any`, route code-splitting, Backend 9, shared "could not load, retry" list state, teacher roster badge shows 0% for students with no classes marked.

## PLAN: roles and institute-teacher dashboard (decided with the owner, 2026-11-03; steps 1-4 ALL DONE - see the last three sections)

**Owner's words, summarised:** the institute dashboard manages ONLY the institute's own teachers and students (never freelancers). The teacher dashboard is for freelance teachers and has everything. Teachers who belong to an institute need their OWN dashboard with limited, safe features.

### The four roles (naming is final)
| Role | Who | Scope |
|---|---|---|
| **Super admin** | the two founders (the owner and his partner) | all institutes/accounts; this is the existing platform-admin panel (`/admin`) |
| **Institute admin** | coaching-centre owner | their institute only: students, teachers, batches, fees, billing, sees everything in it |
| **Institute teacher** | teacher employed by an institute | ONLY their assigned batches; NO money; cannot change structure |
| **Freelance teacher** | independent teacher | their own students, fully separate from institutes (today's teacher dashboard) |
Use the label "Institute admin" in the UI wherever the institute owner is meant; "Super admin" only for the founders.

### Decisions made
1. **Money:** institute teachers never see or touch fees, payments, receipts or billing (fees are between student, parents and the institute admin). Freelancers keep full fee features.
2. **Parent inbox:** per-teacher. An institute teacher sees only messages/PTM requests from parents of THEIR assigned-batch students; the institute admin sees all. (Today all teachers of an institute share one inbox via `owner_scope`.)
3. **`is_owner` teacher flag: REMOVE - CONFIRMED by the owner (2026-11-03).** It was a hidden second admin. Remove the checkbox in `InstituteDashboard.tsx`, the `is_owner` field from create-teacher (`routers/institute.py`, `schemas.py`), the `routers/students.py:49` bypass, and the `auth.py` assignments; add a migration to drop/ignore the column (check `0005`/models) and keep existing rows safe (a former owner-teacher becomes a normal teacher; assign them batches manually). Real power lives only in the institute-admin login.
4. **Admin oversight:** the institute admin should be able to see what each teacher did (attendance marked, tests created, classes taken). Default = yes.
5. **Super admin visibility: YES - CONFIRMED by the owner (2026-11-03).** The super-admin panel (`/admin`, `routers/admin.py`) must show, read-only:
   - for every **institute**: its teachers (name, phone, assigned batches) and its **number of students**;
   - for every **freelance teacher**: the teacher and the **number of students** they have.
   Counts must be computed with SQL `COUNT`/`GROUP BY` (not by loading rows; the existing admin stats already load all subscriptions in Python, do not copy that). Institute students = `Student.institute_id`; freelancer students = `Student.teacher_id` with `institute_id IS NULL` (see `scoping.owner_scope`). Add tests incl. that freelancers and institutes are never mixed. Order in the plan: step 4.

### Verified finding (the reason this work is needed)
Teacher batch assignments (`TeacherBatchAssignment`) are enforced ONLY when adding a student to a batch (`routers/students.py` ~49-58). Every read path (student roster, classes, attendance, tests, announcements, parent requests, analytics) uses `scoping.owner_scope`, which is institute-wide. So today an institute teacher can see and act on EVERY batch of the institute, and also on fees (`routers/payments.py`) and billing pages. The UI hides nothing; this is a backend gap.

### Recommended approach (agreed in principle)
- **Do NOT build a third separate dashboard.** Make the teacher dashboard role-aware: freelancer mode = everything; institute-teacher mode = same screens scoped to assigned batches, with add/delete students, create batches, Fees, Billing removed, plus the institute name.
- **Enforce on the backend**, not just the UI: a teacher calling the API directly must not see other batches or any fee data. Add a second scope function next to `owner_scope` (e.g. `teacher_visible_batch_ids` / a `batch_scope` filter) and use it in classes, attendance, tests, students, announcements, parent requests, analytics. Freelancers (no institute) keep `owner_scope` unchanged.
- **Order:** (1) backend scoping + permission rules + tests (cross-batch leakage tests, fee endpoints 403 for institute teachers, parent-inbox per teacher); (2) role-aware teacher dashboard and Layout nav (hide Fees; hide student add/delete); (3) institute-admin oversight screens (per-teacher activity); (4) super-admin sees institute teachers + student counts, and freelance teachers + student counts (confirmed, no longer optional).
- Rules of the repo still apply: tests with every change, HANDOFF entry per session, UI preview file outside the zip, never set fee state outside `services/fee_ledger.py`.


## Follow-up session: Claude (roles plan step 1: backend scoping, 2026-11-03)

**Asked:** "start the roles plan" = step 1 of the plan above only (backend scoping + permission rules + tests; no UI), plus removing `is_owner`.

### What changed
- **`app/scoping.py`**: new `teacher_scope(db, Model, teacher)` (freelancer = exactly `owner_scope`; institute teacher = `owner_scope` AND the row's batch is in their `TeacherBatchAssignment`s; `Batch` uses its own id; rows with no batch are admin-only; zero assignments = sees nothing), `parent_request_scope(db, teacher)` (per-teacher inbox via the student's batch), `assigned_batch_ids`, `is_institute_teacher`, `forbid_institute_teacher(teacher, what)` (403).
- **Used in** `students`, `batches`, `classes`, `attendance`, `tests`, `communications` (every former `owner_scope(...)` for Batch/Student/ClassSession/Test/Announcement/ParentRequest). Out-of-scope ids return 404 (not 403) so existence doesn't leak.
- **Money = 403 for institute teachers**: new dependency `auth.get_current_freelance_teacher` on ALL teacher endpoints in `routers/payments.py` (due, records, create fees, mark-paid, delete fee, receipts, payout-status, send-reminders-now). `get_billing_actor` now 403s an institute teacher on every `/billing/*` route (after the lock check, so a locked account still gets its `X-Account-Status` header). Institute admin and freelancers unchanged. Student/parent payment endpoints untouched.
- **Structure = 403 for institute teachers**: add student, delete student, CSV bulk import, create/rename/delete batch. (The old "assigned batch only" check `_assert_can_add_to_batch` is gone; the plan's UI list removes these for institute teachers, so the API now matches.) They CAN still reset a student's PIN / parent PIN for students in their batches.
- **Creating content needs an assigned batch**: class, test (`/tests/mcq`, `/tests/document`) and announcement. A batch-less test/announcement is 403 for an institute teacher (it would be invisible to every institute teacher); institute-wide announcements are the admin's.
- **Parent inbox is per teacher**: an institute teacher sees/answers only requests from parents of students in their assigned batches. NOTE: the institute admin has NO inbox screen yet (`/parent-requests` is teacher-only; admin oversight is step 3), so parent requests for a batch nobody is assigned to are currently unseen.
- **`is_owner` removed**: model column, `TeacherCreate`/`TeacherOut` fields, `routers/institute.py` (create-teacher, docstrings), `routers/auth.py` (two assignments), the `InstituteDashboard.tsx` "Owner" checkbox/badge and `client.ts` type. A stray `is_owner` in a request body is ignored (test covers it, and that such a teacher gets no bypass). **Migration `0022_remove_teacher_is_owner.py`** drops the column (batch_alter_table for SQLite; skips if absent; downgrade re-adds it as default false). No rows are touched: a former owner-teacher becomes a normal teacher and **sees NO batches until the institute admin assigns them** (`PUT /institute/teachers/{id}/batches`). Tell existing institutes this before deploying 0022.

### Verified
- **Tests written first** (`tests/test_roles_scoping.py`, 15 tests): batch-B data invisible to batch-A teacher across students, batches, classes, attendance (mark/read/analytics/summary), tests (list/analytics/ungraded), announcements, parent inbox; unassigned teacher sees nothing; reassigning batches takes effect immediately; fee/billing 403s; structure 403s; admin/freelancer unchanged; freelancer cannot see institute data; `is_owner` gone. `tests/test_migration_0022.py`: rows + assignments survive, downgrade/upgrade round-trip.
- Existing tests updated for the new rules (`test_billing_flow`, `test_fixes`, `test_parent_communication`, `test_migration_0019` head = 0022); `mk_teacher` lost its `is_owner` arg.
- Full suite: `cd backend && python -m pytest tests -q` -> **169 passed** (~135 s). `cd webapp && npx tsc --noEmit && npm run build` clean.

### NOT done / still open
- **Step 2 (UI) not started**: until then an institute teacher still SEES the Fees nav item, add-student, create-batch and Billing in the webapp, and those actions now return 403 (shown as errors). Do step 2 next. No UI changed except removing the Owner checkbox, so no preview file this session.
- Steps 3 (admin per-teacher oversight) and 4 (super-admin teacher/student counts with SQL COUNT/GROUP BY) not started.
- Not run: Postgres, migration 0022 on Supabase, a real device, Razorpay live. `TestAttempt`/test-result reads for a batch-less test the teacher created before this change are now hidden from them.
- Not covered: test attempts of students outside the teacher's batch on a batch-less test (hidden with the test).


## Follow-up session: Claude (roles plan step 2: role-aware teacher UI, 2026-11-03)

**Asked:** step 2 of the plan: make the teacher dashboard + nav role-aware instead of building a third dashboard.

### What changed
- **Mode source:** `GET /auth/me` (teacher) now also returns `institute_name` (backend: `schemas.TeacherProfile`, `routers/auth.py` `_teacher_to_profile`; `join-institute` now returns the same profile). `api/client.ts`: `getTeacherMode()/setTeacherMode()/refreshTeacherMode()` cache `{institute, instituteName}` in localStorage key `wandor_teacher_mode`; set at `login()`, at teacher self-signup verify (freelancer), after `joinInstitute()`, cleared in `logout()`. `lib/teacherMode.ts` `useTeacherMode()` starts from the cache and refreshes from `/auth/me`. UI HINT ONLY - the backend (step 1) enforces every rule.
- **Nav (`Layout.tsx`)**: institute teacher loses "Fees"; sidebar caption shows the institute name instead of "WORKSPACE". Freelancer nav unchanged.
- **Routes (`main.tsx`)**: `/payments` -> `FreelancerProtected` (institute teacher redirected home); `BillingProtected` redirects institute teachers home. `AccessBanner` and Settings "Plan & billing" hidden for institute teachers.
- **Students (`ManageStudents.tsx`)**: institute teacher gets no add-student form, no CSV import, no Delete, no "+ New batch", no fee badges, and no fee calls (`listFeeRecords` is not requested); `StudentDetail` got `showFees` (false for institute teachers). Still available: view details (attendance + tests), set parent PIN, reset PIN, batch attendance analytics. Empty states: "No batches assigned yet - ask your institute admin" / "No students in your batches yet".
- **Schedule class / Tests (`ScheduleClass.tsx`, `CreateTest.tsx`)**: no "+ New batch"; test batch is REQUIRED for institute teachers (option text "Select a batch...", client-side guard; backend 403s a batch-less test); "No batches assigned to you yet" message.
- **Dashboard (`Dashboard.tsx`)**: eyebrow shows the institute name; a notice when the teacher has zero assigned batches; the "fees" hint text is freelancer-only.
- Freelancer behaviour is unchanged (checked in the browser: Fees nav, three forms, delete, fees in details, Plan & billing all present).

### Verified
- `cd webapp && npx tsc --noEmit && npm run build` clean. Backend `python -m pytest tests -q` -> **170 passed** (added `/auth/me` institute_name test).
- Real browser run (Playwright/headless Chromium, seeded SQLite, uvicorn :8000 + `vite preview` :4173) for three logins: institute teacher with batch 10A (roster shows only that batch's 2 of 3 students, no fees section, no new-batch buttons, `/payments` + `/billing` redirect home, Settings has no billing), institute teacher with NO batches (empty states + dashboard notice), freelancer (everything). **No HTTP >=400 responses on any of those pages** for the institute teachers (the UI no longer calls the 403 endpoints).
- **Preview (owner's standing rule):** `ui-role-aware-teacher-preview.html` (in the zip root and next to the zip). Double-click, no server/login/backend. It is the real rendered DOM + built CSS captured from the live run, with buttons to switch between: institute teacher (details open), institute teacher with no batches (Students + Home), freelancer, and a dark-mode toggle. Links are disabled. Only the Latin font subsets are embedded.

### NOT done / still open
- Steps 3 and 4 of the plan (admin per-teacher oversight + admin parent inbox; super-admin counts) not started. Reminder from step 1: requests from parents of a batch nobody teaches are unseen until the admin inbox exists.
- Not browser-checked: MarkAttendance page for an institute teacher (it only uses scoped endpoints, no code changed), phone/tablet widths, the Android wrapper, dark mode on the changed pages (only via the preview toggle).
- Existing logged-in teachers have no cached mode until the first `/auth/me` refresh (they briefly render the freelancer nav, then update). Fine, but not instant.
- Still unverified as before: Postgres, migrations 0020-0022 on Supabase, a real device, Razorpay live.


## Follow-up session: Claude (roles plan steps 3 + 4: oversight + super-admin directory, 2026-11-03)

**Asked:** "Roles plan STEP 3 + 4" (the owner picked this as the next task): institute-admin oversight (per-teacher activity + an admin parent inbox), then the super-admin view of institutes/freelancers with student counts via SQL COUNT/GROUP BY. Tests were written first. No migration, no new tables.

### Step 3 - changed (backend, `routers/institute.py`, schemas `TeacherActivity*`, `AdminParentRequestOut`)
- **`GET /institute/teachers/activity?days=30`** (1..365, else 422). Institute-admin only. Per teacher of THIS institute: batches, `classes_taught` (not cancelled, ended inside the window), `classes_cancelled`, `classes_upcoming`, `classes_unmarked` (taught in window with zero attendance rows), `attendance_sessions_marked`, `attendance_marks`, `tests_created` (ALL TIME: `Test` has no `created_at`), `parent_replies`, `last_active_at` (latest attendance mark or parent reply; `null` = no trace, never invented). One GROUP BY query per metric, never per teacher; every query filtered by `institute_id`.
- **`GET /institute/parent-requests?status=new|seen|resolved|open`** = the admin inbox: EVERY parent request of the institute, whatever the batch. Each row adds `batch_teachers` (names assigned to the student's batch), `unassigned` (true when nobody teaches that batch or the student has none - this closes the step-1 gap "requests for a batch nobody teaches are unseen"), `replied_by` (teacher name, or "Institute admin").
- **`PATCH /institute/parent-requests/{id}`**: admin reply/resolve/seen. A reply sets `replied_by_teacher_id = NULL` (an institute admin is not a Teacher row) so `replied_by` reads "Institute admin". Another institute's request id -> 404. The per-teacher inbox (`/parent-requests`) is unchanged.

### Step 4 - changed (backend, `routers/admin.py`, schemas `AdminInstituteRow/AdminFreelancerRow/AdminDirTeacher`)
- **`GET /admin/institutes?q=&limit=&offset=`** (limit 1..500, default 100): name, owner phone, `student_count` (GROUP BY `Student.institute_id`), `teacher_count`, and the teachers (name, phone, assigned batch names). Fixed number of queries regardless of student count (a test asserts the query count does not grow).
- **`GET /admin/freelance-teachers?q=&limit=&offset=`**: teachers with `institute_id IS NULL` and `student_count` = LEFT JOIN `Student` on `teacher_id` AND `institute_id IS NULL`, `COUNT ... GROUP BY` (0 for a teacher with no students). A student with an institute id never counts for a freelancer.
- Read-only, platform-admin only (teacher/institute tokens -> 401/403). `q` searches name/phone with LIKE wildcards escaped.

### Changed - frontend
- `api/client.ts`: `getTeacherActivity`, `listInstituteParentRequests`, `updateInstituteParentRequest`, `listAdminInstitutes`, `listAdminFreelancers` + types.
- **New `pages/InstituteOversight.tsx`** at `/institute/oversight` (InstituteProtected): "Teacher activity" table (7/30/90-day buttons, "None assigned" and unmarked counts highlighted) and "Parent messages" inbox (reply / mark seen / resolve, banner when open messages belong to batches nobody teaches, refresh every 30 s). Styles added to `components/institute-dash.css` (`io-*`, reusing `td-*`).
- `Layout.tsx`: institute nav gained "Teacher activity" (`#activity`) and "Parent inbox" (`#inbox`); icons added in `icons.tsx`.
- `pages/AdminDashboard.tsx`: new read-only `Directory` section under the accounts table: Institutes (students, expandable teacher list with batches) and Freelance teachers (students), with a debounced search box.

### Verified
- New tests: `tests/test_roles_oversight.py` (8) and `tests/test_admin_directory.py` (6). Full suite `cd backend && python -m pytest tests -q` -> **184 passed** (170 before) on SQLite.
- `cd webapp && npx tsc --noEmit && npm run build` clean.
- Headless Chromium against a live local FastAPI (SQLite) + `vite preview`, seeded with 1 institute (2 teachers, 3 batches, 4 students, one unstaffed batch, 3 parent requests), 2 freelancers, a second institute and a platform admin: activity row matched the seeded numbers (2 taught, 1 unmarked, 1 cancelled, 2 marks in 1 class, 1 reply); the unstaffed-batch banner and "No teacher assigned" flag showed; replying from the admin inbox resolved the request; super-admin page showed 4 and 1 students for the institutes, 3 and 0 for the freelancers, expandable teachers, search worked; no horizontal overflow at 320 / 390 / 768 px (dark mode); **zero HTTP >= 400 responses, zero console errors.**
- **Preview (standing rule):** `ui-oversight-preview.html` (zip root and next to the zip). Double-click, no server/login/backend (verified: 0 external requests). Buttons switch between the institute-admin page and the super-admin directory, and toggle dark mode. It is the real rendered DOM + built CSS; system fonts instead of the embedded webfonts, so type looks slightly different from the app.

### NOT done / limits
- `tests_created` is all time (no `created_at` on `Test`); adding that column would need a migration.
- "Classes taught" means "scheduled class that ended and was not cancelled" - there is no check-in, so a class nobody actually held still counts. "Unmarked" is the signal for that.
- Admin replies are stored with `replied_by_teacher_id = NULL` and shown as "Institute admin"; there is no admin identity per reply.
- The admin inbox lists the newest 200 requests; the UI does not page.
- Not run: Postgres (the new queries use `case`, `exists`, `count(distinct)`, `ilike` - standard, but run the suite with `TEST_DATABASE_URL`), a real device / Capacitor wrapper, phone widths other than 320/390/768, migrations 0020-0022 on Supabase.
- No parent notification is sent when the admin replies (check `routers/communications.py` before assuming the teacher path notifies either).

### Still open (carried forward unchanged)
1. Backend 3 + 1: `/uploads` public static mount and ephemeral local disk; move to S3/R2.
2. Backend 5 + 6: parent PIN lockout and OTP send-cost abuse.
3. Real-device pass (Razorpay retry + fee confirm, `Capacitor.isNativePlatform()`, TakeTest, 401 redirect, all dashboards, the PDF download).
4. Deferred deep read of `services/upgrades.py` / `services/subscriptions.py`.
5. Owner decision: `ENFORCEMENT_START` date. Migrations 0020-0022 still unrun on Supabase (tell existing institutes that former owner-teachers lose all batches until assigned).
Also: F4f iframe sandbox, F7 paise vs rupees, F10 `any`, route code-splitting, Backend 9, shared "could not load, retry" list state, teacher roster badge shows 0% for students with no classes marked, stale `IMPLEMENTATION_NOTES.md`.


## Follow-up session: Claude (notifications + oversight changes, 2026-11-03)

**Asked (owner, 5 points):** (1) a teacher can cancel classes; the cancellation notifies students + parents, plus the institute admin when the teacher belongs to an institute; (2) drop "last active" (nobody needs to see whether a teacher is online); (3) admin replies carry no name, teacher replies show the teacher's name; (4) notifications on teacher and admin replies, teachers notified when the admin posts or sends something, admin and teachers notified when a parent sends something; (5) page the admin inbox. Tests written first. No migration.

### What changed
- **New `services/events.py`** = the single place that decides who is told what. Delivery is the existing WhatsApp-then-SMS `services.notify.notify` to PHONE NUMBERS and is logged to `NotificationLog`; there is still no in-app notification centre. Each function takes ids and opens its own session (they run as background tasks); a failing send never breaks the request that triggered it; duplicates are removed; empty phones skipped.
  - `class_cancelled_staff`: after the existing student/parent message (`classes._notify_batch`), tells the institute admin (`Institute.owner_phone`) "<teacher> cancelled <subject> for <batch> (<time>). Reason: ...". Freelancer cancels: students + parents only. Cancelling twice (400) or another batch's class (404) sends nothing.
  - `parent_request_sent` (hooked in `POST /parents/requests`): teachers assigned to the student's batch + the institute admin; a freelancer's student -> that teacher only. A batch with no teacher -> admin only.
  - `reply_sent` (hooked in teacher `PATCH /parent-requests/{id}` and admin `PATCH /institute/parent-requests/{id}`): the parent (`Student.parent_phone`; none = skipped). When the ADMIN replied, the batch's teachers are told too. Status-only changes send nothing.
  - `admin_announcement_posted`: the batch's teachers, or every teacher of the institute for a whole-institute notice.
- **Admin announcements (new, needed for "teachers notified when the admin posts"):** `POST/GET/DELETE /institute/announcements` (institute-admin only; batch must belong to the institute else 404; no batch = whole institute). Stored as `Announcement` with `teacher_id = NULL`; parents already see them (`/parents/announcements`, whole-institute + their batch only; tested). UI: "Announcements" section + sidebar entry on `/institute/oversight`. Note: institute teachers do not see admin whole-institute notices in their own announcement list (teacher scoping needs a batch, step 1 rule); they get the notification.
- **"Last active" removed** from the API (`TeacherActivity.last_active_at`), the queries, the UI column, the note text and the tests. A test asserts the field is gone.
- **`replied_by`** is the teacher's name for a teacher reply and `null` for an admin reply (UI shows just "Reply"). The WhatsApp text for an admin reply says "The institute"; for a teacher it uses the teacher's name.
- **Admin inbox is paged:** `GET /institute/parent-requests?status=&limit=20&offset=0` (limit 1..100, offset >= 0, else 422) now returns `{items, total, limit, offset}` (a BREAKING shape change from the earlier plain list; the only consumer, `InstituteOversight.tsx`, is updated). `total` follows the status filter. UI: 10 per page, Previous/Next, "Page x of y", and the list defaults to OPEN messages with a "Show resolved too" toggle; it steps back a page if the last page empties.

### Verified
- New `tests/test_notifications_roles.py` (16) + updated `tests/test_roles_oversight.py` (9): who is notified in each case above (including the negative cases: other batch, teacher without that batch, canceller not spammed, status-only, no parent phone, provider exception). Full suite `cd backend && python -m pytest tests -q` -> **202 passed**. `tsc` clean, `vite build` OK.
- Headless Chromium against live FastAPI (SQLite), 14 open + 1 resolved messages: pages 1/2 show 10/4 cards, Previous/Next enable/disable correctly, the resolved toggle makes the total 15, an announcement posted to "Class 10A" appears in the list, no overflow at 320/390 px, **zero HTTP >= 400, zero console errors**. Preview regenerated: `ui-oversight-preview.html` (0 external requests).

### NOT done / limits
- **Students cannot send anything today** (there is no student message feature), so "when a student sends something" has nothing to hook. Only parents send (messages / PTM requests). If you want student messages, that is a new feature.
- **No notification when a teacher posts an announcement** (neither to parents nor to the admin): not requested; teacher announcements only show on the parent dashboard as before. Admin announcements notify teachers only, not parents' phones.
- **WhatsApp templates:** the new messages use template names `class_cancelled_staff`, `parent_request_staff`, `parent_reply`, `admin_reply_staff`, `admin_announcement_staff`. Outside Meta's 24-hour window WhatsApp only delivers APPROVED templates; until you create them in Meta Business Manager the send falls back to SMS (which carries the full text). Same situation as the older templates. Twilio/WhatsApp credentials are unset in the sandbox, so real delivery was never exercised; tests replace `notify`.
- Cancelling a class does not notify the OTHER teachers of the institute (only the admin), and an institute admin cannot cancel classes (teacher-only endpoint).
- Still all the "not run" items from the previous section (Postgres, migrations 0020-0022 on Supabase, real device).

## Follow-up session: Claude (deep read of upgrades.py / subscriptions.py, 2026-11-03)

**Asked:** "continue" after reading this file = the long-deferred deep read of `services/upgrades.py`, `services/subscriptions.py` and the code that calls them (`routers/billing.py` upgrade endpoints, the `payments.py` webhook). **Code changed: NONE.** Review only; the items below are a to-do list.

### Verified
- `python -m pytest tests/test_billing_flow.py -k upgrade` -> 12 passed (SQLite, fake Razorpay). Not run: the full suite, Postgres, anything against real Razorpay.

### What is solid (do not "fix")
- Proration maths: integer paise, half-up once, clamps remaining to [0, total], GST after proration; quote and charge agree (`charge - credit == base`).
- Apply is idempotent and safe: the PlanUpgrade row is locked, moves pending -> applied once, verify (browser) and webhook share `apply_paid`. A wrong amount, a changed period, a vanished subscription or a plan already at/above target all become `refund_needed` + an ERROR log, never a silent keep-the-money.
- A failing invoice cannot undo a paid upgrade (savepoint + log). `held_plan` keeps the paid plan only while `current_period_end` equals the upgrade's `period_end`, so it releases at rollover. Subscription webhooks re-fetch current state, which defuses out-of-order events (a late `authenticated` cannot knock an active plan to pending).
- Ownership comes from notes + the locked row, never from the client; verify returns 404 for another owner's order.

### Findings (most important first)
1. **`switch_renewal` falls back too eagerly** (`upgrades.py` ~237-243). ANY exception from `subscription.edit` (timeout, 5xx, rate limit, not only the UPI refusal) triggers `subscription.cancel(cancel_at_cycle_end=1)` and sets `cancel_at_period_end`. If the edit actually succeeded but the response was lost, the subscription ends up cancelled although a plan change was scheduled. Customer who just paid loses the plan at renewal unless they re-subscribe. Fix: fall back to cancel only on the UPI-specific error (match Razorpay's message/code, which needs a real error capture), otherwise set `renewal = "failed"` and leave a retry (the webhook redelivery path already retries when `renewal is None`).
2. **No reuse of an open upgrade order** (`billing.py start_upgrade`). Every tap creates a new Razorpay order + pending row (fee payments already reuse open orders). Two paid orders for one upgrade end as `refund_needed` and need a manual refund. Fix: reuse a pending row for the same subscription, plan and period_end if the amount still matches.
3. **Period start is derived, not stored** (`period_bounds`: end minus one calendar cycle). Razorpay periods are not always calendar-aligned (e.g. anchored on the 29th-31st), so the proration fraction can be slightly off. Store `current_start` from the Razorpay entity (it is in the payload) and use it.
4. **Lock ordering is not symmetric.** `apply_paid` locks PlanUpgrade then Subscription; `apply_razorpay_subscription` reads Subscription without a lock. SQLAlchemy writes only changed columns, so a lost `plan` update looks unlikely, but `status`/period fields could interleave. Low risk; confirm with a threaded test on Postgres.
5. **Pending upgrade rows never expire** (abandoned checkouts accumulate; a stale order paid days later becomes `refund_needed`, which is correct but noisy). Prune or mark expired.
6. Cosmetic: `datetime.utcnow()` / `utcfromtimestamp()` DeprecationWarnings on newer Python (`upgrades.py`, `invoices.py`, `subscriptions.py`).

### Still unverified
Real Razorpay behaviour for `subscription.edit` on UPI (exact error text), `schedule_change_at="cycle_end"`, and whether `current_start` is present in the entity. The Phase 5 test-mode run should capture all three.

### Still open (updated)
1. Backend 3 + 1: `/uploads` public mount + ephemeral disk (move to S3/R2).
2. Backend 5 + 6: parent PIN lockout, OTP send-cost abuse.
3. Real-device pass (Razorpay retry + fee confirm, `Capacitor.isNativePlatform()`, TakeTest, 401 redirect, dashboards, PDF download).
4. ~~Deferred deep read of upgrades.py / subscriptions.py~~ DONE here; follow-ups are findings 1-5 above (1 and 2 are the ones worth doing first).
5. Owner decision: `ENFORCEMENT_START`. Migrations 0020-0022 unrun on Supabase.
Plus: Phase 5 go-live items, F4f, F7, F10, code-splitting, Backend 9, shared list-error state.

### How to resume in a different account
Unzip, read the last three sections of this file, `cd backend && pip install -r requirements.txt pytest && python -m pytest tests -q`; frontend `cd webapp && npm ci && npx tsc --noEmit && npm run build`. Start with findings 1 and 2 above, tests first.

## Follow-up session: Claude (gap audit across all dashboards, 2026-11-03)

**Asked:** "check for gaps in all the dashboards and between the dashboards". **Code changed: NONE.** Method: read `main.tsx` routes, `Layout.tsx` nav, every backend router's endpoint list, the client functions, and traced who can create/see/act on each kind of data. NOT done: no browser run, no new tests. Findings are from reading code (each was confirmed against the source, not inferred from this file).

### Verified OK
- Every sidebar `#anchor` (student, parent, institute) has a matching element id: no dead links. All role routes are guarded; each role's nav matches its routes.

### A. Broken flows (a role cannot complete its job)
1. **Nobody can create or see fees for an institute.** `FeeRecord` is created in exactly one place (`payments.py create_fees`) and every teacher endpoint under `/payments/*` depends on `get_current_freelance_teacher`. Institute teachers get 403 (step 1 rule) and the institute admin has NO fee endpoints or UI. Consequences: institute students never get fee records, so the student/parent Fees sections, receipts, reminders, fee notices and online collection (`Institute.razorpay_account_id`, plan flag `online_fee_collection`) are unreachable for institutes, and the institute overview's "Fees collected / pending / overdue" can only ever read 0. Plan decision 1 said fees are "between student, parents and the institute admin" but the admin side was never built. Needs an owner call, then: institute-admin fee routes (create/records/mark-paid/delete/reminders/payout-status) reusing `fee_ledger.py`, plus a Fees page and nav entry.
2. **Parent login cannot be activated by the institute admin.** `parent_pin_hash` is written only by `POST /students/{id}/set-parent-pin` (teacher scope). A student added by the admin (`POST /institute/students`) or sitting in a batch with no assigned teacher has no way to get a parent login until a teacher is assigned. The admin's student page (`InstituteStudents.tsx`) offers only Add and Delete: no details panel, no reset student PIN, no parent PIN, no batch change.

### B. Missing links between dashboards
3. **Students see no announcements** (no `/students/announcements`; parents do). Teacher and admin notices never reach the student dashboard.
4. **Parents see no class schedule.** Cancellations/reschedules reach a parent only as WhatsApp/SMS, and only when `parent_phone` is set (and Meta templates approved, else paid SMS). Everything cross-dashboard is phone-message based: there is no in-app notification centre, so a missing phone number means no trace anywhere.
5. **Institute admin is read-only on teaching**: cannot cancel/reschedule a class (they get the cancel alert but cannot act), sees only 4 upcoming classes, no timetable, no attendance or test results, no per-student detail (the teacher's `StudentDetail` is not reused).
6. **One-way messaging.** Parents can message; students cannot (known). Teachers/admin cannot message one parent, only broadcast announcements. Admin announcements notify teachers only, not parents' phones; teacher announcements notify nobody by phone.
7. **Institute teachers cannot see the admin's whole-institute notices** in their own announcement list (they only get the phone alert; known from step 1 scoping).

### C. Missing basics inside a dashboard
8. **No way to edit a student after creation**: there is no `PATCH /students/{id}` for teachers/admin (only the student's own `/me`). A wrong batch, phone or `parent_phone` (which drives all notifications) can only be fixed by delete + re-add (blocked if the student has paid fees).
9. **Batch rename/delete and delete-test have no UI**: `renameBatch`/`deleteBatch` exist in `client.ts` and the backend, but no page calls them; there is no delete/edit for tests, classes' details beyond reschedule, or announcements (delete only).
10. Dead/legacy: client functions `listDueFees` (`/payments/due`), `myChildFees` (`/parents/fees`), `setTeacherMode` are unused.
11. Super admin is read-only and fee/billing blind: the directory lists institutes, teachers and student counts but no fees, invoices or per-institute subscription detail (the accounts table has plan/status/ban only).
12. Late attendance still not shown to students or in the teacher's per-student detail; parent WhatsApp alert fires for absent only (known, restated).

### Suggested order
1 (decide fees for institutes, then build) -> 2 + 8 (admin student actions + edit-student endpoint) -> 3 + 4 (student announcements, parent schedule: small, read-only) -> 5 -> 9 -> 6 -> rest. Items 1, 2, 8 change who can touch money/credentials: tests first, and keep the rule that fee state changes only through `services/fee_ledger.py`.

### Still open (carried forward unchanged)
Backend 3 + 1 (uploads), Backend 5 + 6 (PIN lockout, OTP cost), real-device pass, upgrades findings 1-5 (previous section), `ENFORCEMENT_START`, migrations 0020-0022 unrun on Supabase, Phase 5 go-live items, F4f, F7, F10, code-splitting, Backend 9, shared list-error state.


## Follow-up session: Claude (built the two broken flows from the gap audit, 2026-11-03)

**Asked:** "complete the broken flows part" = gap audit A1 (institute fees) + A2 (admin student upkeep). **Both done.** Assumption made (you did not answer the open question): institute fees work exactly like a freelancer's, run by the institute admin; institute teachers still never see money (step 1 rule unchanged).

### What changed
Backend
- NEW `routers/institute_fees.py` (registered in `main.py`): `/institute/fees` = `GET /records`, `POST ""` (create for batch/students), `POST /{id}/mark-paid`, `DELETE /{id}`, `GET /receipts/{payment_id}`, `GET /payout-status`, `POST /send-reminders-now`. Thin wrappers that call the existing handlers in `routers/payments.py` with a stand-in actor `SimpleNamespace(institute_id=<institute>, id=None)` (`owner_scope`/`owner_for_teacher` only read those two fields), so fee ledger rules, partial payments, receipts, notices and plan gating are the SAME code as for freelancers. Fee state still changes only via `services/fee_ledger.py`. NOTE: if `owner_scope` or `subs.owner_for_teacher` ever start reading another attribute of the teacher, the stand-in must grow with it (the tests will fail loudly).
- `routers/institute.py` (end of file): `PATCH /institute/students/{id}` (name, phone, parent_phone, batch_id; only sent fields change, null clears parent_phone/batch_id; phone unique per institute; batch must be this institute's), `POST /institute/students/{id}/set-password`, `POST .../set-parent-pin`, `GET .../attendance-summary`, `GET .../tests`. All 404 for another institute's student. New schema `InstituteStudentUpdate`.
Frontend
- `api/client.ts`: fee functions (`listFeeRecords`, `createFees`, `markFeePaid`, `deleteFee`, `getPayoutStatus`, `sendFeeRemindersNow`, `getReceipt`) and `studentAttendanceSummary`/`studentTests` are now role-aware (`institute_admin` -> the new routes); new `updateInstituteStudent`, `setInstituteStudentPassword`, `setInstituteParentPin`.
- `/institute/fees` route + "Fees" in the institute sidebar; the existing `Payments` page is reused (role-aware batch/student lists).
- `InstituteStudents.tsx`: per student, View details (attendance, tests, fees via `StudentDetail`), Edit, Set/Reset parent PIN, Reset PIN, Delete; shows "Parent login on / No parent login yet" and a pending-fees badge.
Tests: `tests/test_institute_fees_students.py` (9). Full suite 211 passed (was 202), `tsc` and `vite build` clean.

### Verification beyond the unit tests
- Mutation check: removing the student-lookup institute filter, the batch validation on edit, and the fee actor's institute scope each made a test fail (then restored).
- Real browser run (Playwright, headless Chromium, real FastAPI + built frontend, SQLite): admin login -> Fees -> add a fee for a batch -> record a part payment (PART-PAID) -> Students -> View details -> Edit (new batch + parent phone) -> Set parent PIN -> a parent logged in with that PIN and sees the fee. No HTTP errors >= 400, no console errors, no horizontal overflow at 390 px on both pages. Screenshots: `ui-institute-fees-screenshot.png`, `ui-institute-students-screenshot.png` (stand in for preview HTML since these are the real pages).
- NOT verified: real Razorpay (institute payout account is still not linkable by anyone in the UI: `Institute.razorpay_account_id` is set by the platform; the Fees page says "ask Wandor"), Postgres, a real phone.

### Gap audit status
A1 institute fees: DONE. A2 admin parent-PIN / student upkeep: DONE (also covers audit item 8 for the admin; the TEACHER side still has no edit-student endpoint).
Still open from the audit: B3 student announcements, B4 parent schedule + no in-app notifications, B5 admin read-only on classes/timetable/tests, B6 messaging/announcement notifications, B7 institute teachers cannot see admin notices, C8 (teacher-side) edit student, C9 batch rename/delete + test delete UI, C10 dead client fns, C11 super admin fee/billing blindness, C12 late attendance display. Suggested next: B3 + B4 (small, read-only), then C8 for teachers.
Carried forward unchanged: upgrades findings 1-5 (switch_renewal fallback first), uploads, PIN lockout/OTP cost, real-device pass, `ENFORCEMENT_START`, migrations 0020-0022 unrun on Supabase, Phase 5 go-live items, F4f, F7, F10, code-splitting, Backend 9, shared list-error state.
Resume: unzip, `cd backend && pip install -r requirements.txt pytest && python -m pytest tests -q`; `cd webapp && npm ci && npx tsc --noEmit && npm run build`.


## Follow-up session: Claude (gap audit step 1: student announcements + parent class schedule, 2026-11-03)

**Asked:** work through the remaining gaps one by one; this is step 1 = audit B3 (students see no announcements) and the schedule half of B4 (parents see no class schedule). **Both done.** NOT done from B4: the in-app notification centre (see below).

### What changed
Backend (read-only, no schema change, no migration)
- `routers/communications.py`: new shared `announcements_for_student(db, student)` (institute/teacher-wide + the student's own batch, newest 20). `/parents/announcements` now calls it, so parent and student lists cannot drift.
- `routers/students.py`: NEW `GET /students/me/announcements` (student login only).
- `routers/classes.py`: shared `student_classes(db, student)` (the student's batch schedule, cancelled included, newest 100); `/classes/my` now calls it.
- `routers/parents.py`: NEW `GET /parents/classes` (parent login only) = the child's schedule, identical to what the student sees.
Frontend
- `client.ts`: `myAnnouncements()`, `myChildClasses()`.
- Student home: new Announcements section (`#announcements`, show 3 / show all) + "Announcements" in the student sidebar.
- Parent dashboard: new "Class schedule" panel (`#classes`, next 6, cancelled shown struck-through for a week) + "Class Schedule" in the parent sidebar.
- Copy: the teacher/admin announcement screens and delete confirmations now say "Parents and students".
Tests: `tests/test_student_parent_views.py` (6): batch/institute/freelancer scoping, student list == parent list, parent classes == student classes, no-batch student, role enforcement (teacher/student/parent tokens, anonymous). Full suite 217 passed (was 211). `tsc` + `vite build` clean.

### Verification
Mutation checks: removing the batch filter, the institute/teacher scope, or the class batch filter each made a test fail (restored). Real browser run (Playwright, real API, built frontend): student logs in -> sees the institute-wide and own-batch notices, NOT another batch's; parent logs in -> sees the scheduled and the cancelled class, NOT another batch's class; no HTTP >= 400, no console errors, no horizontal overflow at 390 px. Screenshots: `ui-student-announcements-screenshot.png`, `ui-parent-class-schedule-screenshot.png`. Not verified: a real phone, Postgres.

### Decisions / assumptions to know
- Announcements are now visible to students as well as parents. They were written as "for parents" originally; nothing in an announcement is parent-private by design (private parent<->teacher messages are a separate table), but tell teachers this if it matters.
- No migration needed.

### Gap audit status
DONE: A1, A2, B3, B4-schedule.
Still open: B4 in-app notification centre (everything cross-dashboard is still WhatsApp/SMS only), B5 admin cancel/reschedule + timetable + class-level views, B6 messaging (student->teacher, teacher->one parent, admin announcements -> parents' phones), B7 institute teachers cannot see admin notices, C8 TEACHER-side edit student, C9 batch rename/delete + test delete UI, C10 dead client fns, C11 super-admin fee/billing visibility, C12 late attendance display.
Next planned (agreed order): step 2 = teacher-side edit student + batch rename/delete + test delete UI.
Carried forward: upgrades findings 1-5, uploads, PIN lockout/OTP cost, real-device pass, `ENFORCEMENT_START`, migrations 0020-0022 unrun on Supabase, Phase 5 go-live items, F4f, F7, F10, code-splitting, Backend 9, shared list-error state.


## Follow-up session: Claude (gap audit step 2: teacher edit student + batch rename/delete + test delete, 2026-11-04)

**Asked:** work through the remaining gaps one by one; this is step 2 = audit C8 (teacher-side edit student) and C9 (batch rename/delete UI, test delete UI). **All done.** Two things were bigger than the audit said: the institute admin had NO batch rename/delete at all (backend missing), and `DELETE /tests/{id}` did not exist anywhere (backend missing, not just UI).

### What changed
Backend (no schema change, no migration)
- `routers/students.py`: NEW `PATCH /students/{id}` (teacher). Only sent fields change; null clears `parent_phone`/`batch_id`. Freelancer: name, phone (unique in own roster), parent_phone, batch (must be own). **Institute teacher: name + parent_phone only, for students in their assigned batches; sending `phone` or `batch_id` = 403** (phone is the student's login, batch is structure = institute admin). Out-of-scope student = 404. Decision made by me, not the owner: tell me if institute teachers should be able to move students between batches.
- `services/batch_ops.py` (NEW): `rename_batch` / `delete_batch` rules, shared by `routers/batches.py` (freelancer; refactored onto it, behaviour unchanged) and NEW `PATCH/DELETE /institute/batches/{id}` (institute admin, institute-scoped, other institute = 404). Delete is still blocked (409) while classes use the batch; students/tests go to "no batch"; teacher grants and batch-only notices are removed. Route functions in `batches.py` were renamed `rename_batch_route` / `delete_batch_route` (nothing imported them).
- `routers/tests.py` + `services/cleanup.py`: NEW `DELETE /tests/{id}?force=`. `teacher_scope` (freelancer own tests; institute teacher only tests in assigned batches; batch-less institute tests = 404). A test with attempts returns 409 with the count unless `force=true`; force deletes attempts + questions + test. NOT added: institute-ADMIN test delete (the admin has no tests list yet; belongs with audit B5).
- `schemas.py`: `StudentUpdate` (alias of `InstituteStudentUpdate`).
Frontend
- `client.ts`: `updateStudent`, `deleteTest(id, force)`, `renameInstituteBatch`, `deleteInstituteBatch` (`renameBatch`/`deleteBatch` already existed).
- NEW `components/BatchManager.tsx` (rename inline, delete with confirm, server errors shown as-is), used by `ManageStudents.tsx` (freelancer only, behind "Rename or delete batches") and `InstituteDashboard.tsx` (replaces the plain batch-name line).
- `ManageStudents.tsx`: Edit button + inline form. Institute teacher sees only name + parent phone and a hint that phone/batch are the admin's.
- `CreateTest.tsx`: Delete per test; confirm, then on 409 a second confirm showing the attempt count, then `force=true`.

### Verified
- Tests first (`tests/test_step2_edit_delete.py`, 15; 14 failed before the code). Full suite **232 passed** (was 217). `tsc --noEmit` and `vite build` clean.
- Mutation checks (each made a test fail, then restored): test delete without `teacher_scope`; institute batch lookup without the institute filter; institute-teacher phone/batch guard removed.
- Real browser (Playwright, headless Chromium, real FastAPI + built frontend, SQLite, three logins): freelancer edits name/phone/parent/batch, duplicate phone shows the inline error, renames a batch, delete of a batch with a class is blocked with the server message, deletes a batch (its student shows "No batch"), deletes a test with no attempts and an attempted test via the second confirm; institute teacher sees no phone/batch inputs, saves a name + parent phone, has no batch manager; institute admin renames and deletes a batch. Only 4xx responses were the three intended ones (400 duplicate phone, 409 batch with classes, 409 attempted test). No console errors. No horizontal overflow at 390 px. Screenshots: `ui-step2-*-screenshot.png`.
- NOT verified: Postgres, real device, dark mode on the new controls, Razorpay live.

### Known limits
- Batch name clash uses `ILIKE` like create does, so `%`/`_` in a name act as wildcards (pre-existing).
- Deleting a document test leaves its uploaded file on disk.

### Gap audit status
DONE: A1, A2, B3, B4-schedule, C8, C9.
Still open (next, in order): B4 in-app notification centre, B5 admin cancel/reschedule + timetable + class-level attendance (+ admin test list/delete), B6 messaging, B7 institute teachers cannot see admin notices, C10 dead client fns, C11 super-admin fee/billing visibility, C12 late attendance display.
Carried forward: upgrades findings 1-5 (switch_renewal fallback first), uploads, PIN lockout/OTP cost, real-device pass, `ENFORCEMENT_START`, migrations 0020-0022 unrun on Supabase, Phase 5 go-live items, F4f, F7, F10, code-splitting, Backend 9, shared list-error state.


## Follow-up session: Claude (gap audit B4: in-app notification centre, 2026-11-04)

**Asked:** "In-app notification centre: cancellations still reach people only by WhatsApp or SMS." **Done, for all four logins** (teacher, student, parent, institute admin).

### What changed
- **Migration 0023** (`alembic/versions/0023_notifications.py`) + model `Notification` (`notifications` table: recipient_role, recipient_id, kind, title, body, link, created_at, read_at; index on role+id+created_at). One new table, downgrade drops it. **Run `alembic upgrade head` on Supabase** (head is now 0023).
- `services/inapp.py` (NEW): writes rows by RECIPIENT ID, so it works with no phone number and when WhatsApp/SMS fails. Never raises, commits itself. It runs BEFORE the external sends everywhere it is wired in.
- Who gets a row (mirrors the WhatsApp events): class scheduled / rescheduled / cancelled -> the batch's students + parents; cancel also -> the institute admin; absent mark -> that student's parent; test result -> student + parent; teacher OR admin announcement -> the students + parents who can see it (batch notice = that batch only); parent message/PTM -> the batch's teachers + admin (freelancer: that teacher); teacher reply -> parent; admin reply -> parent + batch teachers; admin announcement -> the teachers concerned.
- `student` and `parent` rows use the STUDENT's id with different roles, so they are separate inboxes. **A parent only gets a row if the child has a parent login (parent_pin_hash)**: nobody could read it otherwise (and a parent given a PIN later does not see older rows).
- `routers/notifications.py` (NEW): `GET /notifications?limit&unread_only` (items + unread_count), `GET /notifications/unread-count`, `POST /notifications/{id}/read` (idempotent), `POST /notifications/read-all`. `auth.get_inbox_actor` accepts the four roles and runs the same lock/existence checks as each role's own dependency; platform-admin token = 401. Someone else's id = 404.
- Hooks: `routers/classes.py`, `attendance.py`, `tests.py` (`_notify_result`), `communications.py`, `institute.py` (admin announcement), `services/events.py`. `services/cleanup.py` purges a deleted student's (student + parent) and teacher's rows.
- Frontend: `lib/useNotifications.ts` (polls the cheap unread-count every 60 s while the tab is visible and on focus; loads the list when the panel opens; errors are swallowed), `components/NotificationBell.tsx` + `notifications.css`, wired once in `Layout.tsx`: a "Notifications" row at the top of the desktop sidebar and a bell in the mobile top bar, one shared panel (Esc / backdrop / X close, Mark all read, click = mark read + go to the right section). Every role already renders through `Layout`, so no page changed.

### Verified
- Tests first (`tests/test_inapp_notifications.py`, 15; `tests/test_migration_0023.py`, 1; head assertions in `test_migration_0019/0022` moved to 0023). Full suite **248 passed** (was 232). `tsc --noEmit`, `vite build` clean.
- Mutation checks, each made a test fail and was restored: parent row without a parent login; role filter dropped from the inbox query; mark-read not scoped to the caller; read-all not scoped to the caller.
- Real browser (Playwright, real FastAPI + built frontend, SQLite): real cancel / reschedule / admin announcement / parent message, then student (3 unread -> click goes to /home#classes and the badge drops to 2 -> Mark all read -> reload stays 0), parent on a 390 px phone in dark mode (no horizontal overflow, panel inside the viewport), institute admin (click goes to /institute/oversight#inbox) and institute teacher each see the right items. Screenshots: `ui-notifications-*-screenshot.png`.
- A bug found and fixed by the browser run: the badge did not drop right after a click (optimistic update read a flag set inside a React state updater); now decided from a ref.
- NOT verified: Postgres, real device, screen reader, many tabs open at once.

### Known limits
- Rows are never pruned (about 2 rows per student per class change). Add a nightly delete of rows older than ~90 days when volume matters.
- Polling, not push: a new notification shows within about a minute (immediately on tab focus). No browser/phone push.
- Fee reminders and fee notices (`fee_reminders.py`, `fee_notices.py`) do NOT create in-app rows yet. Parents already see fees in the portal.
- Admin announcements still do not reach parents' PHONES (that is B6); parents do now see them in the bell.
- Teachers' bell shows admin notices, but the teacher's own announcements LIST still lacks them (that is B7).

### Gap audit status
DONE: A1, A2, B3, B4 (schedule + notification centre), C8, C9.
Still open (next, in order): B5 admin cancel/reschedule + timetable + class-level attendance (+ admin test list/delete), B6 messaging, B7 institute teachers cannot see admin notices, C10 dead client fns, C11 super-admin fee/billing visibility, C12 late attendance display.
Carried forward: migrations 0020-0023 unrun on Supabase, upgrades findings 1-5 (switch_renewal fallback first), uploads, PIN lockout/OTP cost, real-device pass, `ENFORCEMENT_START`, Phase 5 go-live items, F4f, F7, F10, code-splitting, Backend 9, shared list-error state.


## Gap audit: the open list (written 2026-11-04; B5, B7, C10, C12 are now DONE, see the LAST section for current status)

Letters are the audit's own labels. DONE items are listed so the numbering makes sense. **Order below is the agreed order. Take them one at a time when the owner says "go".**

DONE: A1 institute fees (admin creates fees, records payments, sends reminders); A2 admin student upkeep (edit student, set parent + student PINs, view details); B3 student announcements; B4 (a) parent class schedule, (b) in-app notification centre; C8 teacher-side edit student; C9 batch rename/delete UI (freelancer + institute admin) and test delete (teachers); B7, C10, C12 (done later the same day, see the next section).

STILL OPEN, in order (B7, C10 and C12 are DONE: they are kept below, marked, only so the numbering matches the audit):
1. **B5 Institute admin on classes.** The admin cannot cancel or reschedule a class, cannot see the timetable, and cannot see class-level attendance. Build: admin cancel + reschedule (reuse the teacher rules in `routers/classes.py`: cannot cancel an already-cancelled or finished class; the same notifications to the batch via `classes._notify_batch` + `inapp.class_changed`; no "teacher cancelled" message to the admin about their own action), an institute-wide timetable view, class-level attendance view (who was present/absent/late for a class). ALSO owed from step 2: an admin tests list with delete (the owner agreed: it belongs here; `services/cleanup.delete_test` already does the work, the admin route and list do not exist). Admin batch rename/delete already exists.
2. **B6 Messaging.** (a) Students cannot message anyone. (b) Teachers cannot message a single parent (today only parent -> teacher requests and replies exist: `ParentRequest`). (c) Admin announcements do not reach parents' PHONES (WhatsApp/SMS): the in-app bell and the parent dashboard already show them; `services/events.py` only tells the teachers by phone. Decide rules with the owner before building: who can message whom, and what it costs in WhatsApp quota (money model: notification quota per student per month, extra messages Rs 0.40 each).
3. ~~DONE~~ **B7 Institute teachers cannot see the admin's notices in their own announcements list** (`GET /announcements` is `teacher_scope`d and filters to teacher-authored rows; the bell already tells them).
4. ~~DONE~~ **C10 Minor: unused legacy client functions** in `webapp/src/api/client.ts` (find with a grep of exports with no importer, delete them, `tsc` must stay green).
5. **C11 Super admin cannot see fees or per-institute subscription details** (`routers/admin.py`, `/admin` UI). Use SQL COUNT/GROUP BY, never load rows (house rule from the roles plan); keep freelancers and institutes separate.
6. ~~DONE~~ **C12 Minor: late attendance is not shown to students** (late is stored since migration 0021 and shown to teachers/parents; the student dashboard does not show it).

Owner decisions already made (do not re-ask): institute teachers can NOT move students between batches or change a student's phone, only the admin can (they may fix name + parent phone for their assigned batches); a test with student attempts needs a second, explicit confirm (`force=true`) to delete; batch delete stays blocked while class sessions use the batch; parents get in-app rows only when the child has a parent login.

Carried forward (not part of the audit, still open): run migrations 0020-0023 on Supabase (`alembic upgrade head`; head is 0023); upgrade findings 1-5 with the `switch_renewal` fallback first; file uploads are publicly reachable; parent PIN lockout and OTP cost abuse; real-device pass; `ENFORCEMENT_START`; Phase 5 go-live items of the payments roadmap; F4f, F7, F10, code-splitting, Backend 9, shared list-error state.

How to repeat the browser checks: `scripts/e2e/README.md`.


## Follow-up session: Claude (gap audit B7 + C12 + C10, 2026-11-04)

**Why these three:** the owner had about half of a 5-hour usage limit left, so I took the small items that could be finished and verified fully. B5 (admin classes) and B6 (messaging) are larger and were NOT started; they are still the next items, in that order.

### B7 institute teachers cannot see the admin's notices: DONE
- `routers/communications.py` `GET /announcements`: an institute teacher now sees institute-wide notices (no batch) plus notices for their ASSIGNED batches, whoever wrote them; before, `teacher_scope` hid the institute-wide ones. Other batches and other institutes stay invisible. Freelancers unchanged.
- **Permission fix found on the way:** `DELETE /announcements/{id}` was scoped by batch only, so an institute teacher could delete a notice the admin wrote for their batch. It is now author-only (`teacher_id == teacher.id`): 404 otherwise. The admin still deletes their own via `/institute/announcements/{id}`.
- `AnnouncementOut.from_admin` (new, default false) = no teacher author. Teacher UI (`ParentInbox.tsx`): shows "From your institute admin" and hides Delete on those rows.
- Tests first (`tests/test_b7_teacher_announcements.py`, 6; 5 failed before). Mutation checks: delete not author-only; list not limited to the teacher's own institute: both made tests fail, restored.
- Browser (`scripts/e2e/b7_check.py`, real stack, institute teacher): admin notice labelled and without Delete, teacher's own with Delete.

- **Deliberate change to a recorded rule (owner: tell me if you want it back):** the roles plan said "no assignments = a teacher sees nothing". `tests/test_roles_scoping.py` encoded that for `/announcements` and also expected institute-wide notices to be hidden from teachers. Both expectations were updated (`test_announcements_are_limited_and_need_an_assigned_batch`, `test_unassigned_teacher_sees_nothing`): every teacher of an institute, assigned or not, now sees the institute-wide notices; everything else stays invisible until a batch is assigned. Reason: the bell already told all of the institute's teachers about those notices, so an empty list would have contradicted it. To revert, restrict the `Announcement.batch_id.is_(None)` branch in `list_announcements` to teachers with at least one assigned batch.

### C12 late attendance not shown to students: DONE (frontend only)
- The student's own `GET /attendance/me/summary` already returned `late_count` (shared `_summary_for`); only the parent page used it. `pages/StudentHome.tsx` attendance tile now shows "N class(es) late" under the % when N > 0.
- Added the missing regression test `tests/test_c12_student_late.py` (the student route reports late_count, late counts as present); mutation (late_count forced to 0) fails it. Browser: tile reads "100% | 1 class late".

### C10 unused legacy client functions: DONE
- Found by script (141 exported functions in `webapp/src/api/client.ts`, referenced nowhere else and not inside the file): only `listDueFees` and `myChildFees`. Removed. Their backend routes (`GET /payments/due`, `GET /parents/fees`) were left alone (not part of the ask).

### Verified / NOT verified
- Full backend suite: **255 passed** (was 248: +6 B7, +1 C12; two older tests in `test_roles_scoping.py` were updated, see above). `tsc --noEmit` and `vite build` clean after every change. Screenshots: `ui-b7-teacher-announcements-screenshot.png`, `ui-c12-student-late-screenshot.png`.
- NOT verified: Postgres, real device, dark mode on the two small UI changes. The browser checks inject a token instead of logging in through the form (so the teacher-mode flag is unset and `/billing/me` returns 403 in those runs: a harness artifact, not an app bug).

### Gap audit status
DONE: A1, A2, B3, B4, B7, C8, C9, C10, C12.
OPEN, in order: **B5** admin cancel/reschedule + timetable + class-level attendance (+ admin tests list/delete, owed from step 2), **B6** messaging (ask the owner the rules and WhatsApp cost first), **C11** super admin cannot see fees or per-institute subscription details. (The "Gap audit: the open list" section above has the full scope for each; ignore B7/C10/C12 there, they are done.)
Carried forward unchanged: migrations 0020-0023 not yet run on Supabase (head 0023); upgrade findings 1-5 with the `switch_renewal` fallback first; file uploads publicly reachable; parent PIN lockout and OTP cost abuse; real-device pass; `ENFORCEMENT_START`; Phase 5 go-live items; F4f, F7, F10, code-splitting, Backend 9, shared list-error state.

## Follow-up session: gap audit B5 (institute admin on classes), 2026-11-04
Asked: "lets do b5 first". Standing rules followed: tests first, mutation checks, real-browser run, three deliverables (zip, this file, `ui-b5-classes-preview.html`).

### What changed
- **Shared cancel/reschedule.** `routers/classes.py` now has `cancel_session(...)` and `reschedule_session(...)`; the teacher routes call them (behaviour unchanged, regression test included). The institute admin's routes call the same functions, so the rules (already-cancelled 400, already-happened 400, reschedule only while scheduled) cannot drift. A teacher cancel still tells the institute admin (`class_cancelled_staff`); an admin cancel tells nobody about the admin's own act.
- **New admin routes** in `routers/institute.py` (all `get_current_institute_admin`, all institute-scoped, other institute = 404):
  - `GET /institute/classes?date_from&date_to&batch_id&teacher_id&status` timetable. Dates are LOCAL dates, both inclusive. Default window: last 7 days to next 30 days. Max range 92 days (400), max 300 rows. `status` = scheduled | completed | cancelled (completed is derived: scheduled and ended). Counts come from grouped SQL, never loaded rows.
  - `POST /institute/classes/{id}/cancel`, `POST /institute/classes/{id}/reschedule` (return `InstituteClassRow`).
  - `GET /institute/classes/{id}/attendance`: roster = batch as it is now UNION anyone with a mark for that class (a student moved afterwards keeps their history). Status per student: present | late | absent | unmarked.
  - `GET /institute/tests` (capped at 500) and `DELETE /institute/tests/{id}?force=`: same rule as the teacher's delete (409 with the attempt count unless `force=true`).
- **Counting rule:** late counts as present (`present_count` includes `late_count`). `unmarked_count` = current batch size minus marks that belong to the current roster.
- **New in-app notice** `inapp.class_changed_by_admin` (kind `class_changed_by_admin`, link `/`): the class's teacher plus teachers assigned to its batch. In-app only: no WhatsApp/SMS to teachers (decision, easy to add via `events.py`).
- `timeutil.local_day_start_utc(date)` added.
- No model change, no migration (head still 0023).
- **Frontend:** `pages/InstituteClasses.tsx` at `/institute/classes` (sections `#timetable` and `#tests`), sidebar links "Classes" and "Tests", 6 client functions at the end of `api/client.ts`, `ic-*` CSS appended to `institute-dash.css`. Phones (<= 700px): both tables become stacked cards via `data-label`. Delete of an attempted test shows a second confirm naming the result count, then sends `force=true`.

### Verified / NOT verified
- New file `backend/tests/test_b5_admin_classes.py`: 19 tests. Full backend suite: **274 passed** (was 255). `tsc --noEmit` and `vite build` clean.
- Mutation checks (each made a test fail): class lookup without institute filter, test delete without institute filter, admin cancel notifying the admin, `force` ignored, late not counted as present, timetable not institute-scoped, moved student dropped from the roster.
- Real browser (Playwright, seeded SQLite, built frontend): timetable, roster, move, cancel with reason, status filter, delete unattempted test, delete attempted test via second confirm, empty state, 390 px dark mode (theme key is `wandor_theme`), no sideways scroll. Only expected 4xx: the 409 on the attempted test. Scripts: `scripts/e2e/b5_seed.py`, `b5_check.py`.
- NOT verified: Postgres, real device, screen reader, the new page with dozens of institutes' worth of data.
- Known limits: deleting a document test leaves its uploaded file on disk (as before); the timetable is a list, not a week grid; no admin "schedule a class" (teachers still do that).

### Gap audit status
DONE: A1, A2, B3, B4, B5, B7, C8, C9, C10, C12.
OPEN, in order: **B6** messaging (ask the owner who can message whom and the WhatsApp quota cost first), **C11** super admin cannot see fees or per-institute subscription details (SQL COUNT/GROUP BY, never load rows).
Carried forward unchanged: migrations 0020-0023 not yet run on Supabase (head 0023); upgrade findings 1-5 with the `switch_renewal` fallback first; file uploads publicly reachable; parent PIN lockout and OTP cost abuse; real-device pass; `ENFORCEMENT_START`; Phase 5 go-live items (see "WHAT TO DO NEXT (billing)"); F4f, F7, F10, code-splitting, Backend 9, shared list-error state.


## Follow-up session: gap audit B6 (messaging), 2026-11-06
Asked: "go" on B6 after the owner settled the rules (below). Standing rules followed: tests first, mutation checks, real-browser run, three deliverables (zip, this file, `ui-b6-messaging-preview.html`).

### Rules agreed with the owner (do not re-ask)
- Announcements carry a **priority**: `normal` (in-app only, no phone cost) or `important` (in-app AND students' + parents' phones by WhatsApp/SMS, one message per distinct phone).
- Phone delivery is a **per-account switch, default OFF, flipped only by the PLATFORM ADMIN** (institute: `Institute.phone_alerts_enabled`; freelancer: `Teacher.phone_alerts_enabled`; an institute teacher follows the institute's). Off = important notices still go in-app, nothing goes to phones. Institutes can read the switch, never change it.
- **Teacher -> ONE parent**: only for a student in the teacher's scope. In-app if the parent has a login; a phone message ONLY when the parent has no login AND the switch is on. Always saved.
- **Student -> teachers** "please contact me": the student's batch teachers (freelancer: their teacher), in-app only, never a phone message. Rate limit 5/min and 20/day per student.
- The teacher/admin -> student direction, student-to-student and admin-as-recipient of inquiries were NOT asked for and are not built.

### What changed
- **Migration 0024** (`0024_messaging.py`, head is now 0024): `institutes.phone_alerts_enabled`, `teachers.phone_alerts_enabled` (BOOLEAN NOT NULL, default false), `announcements.priority` (default 'normal'), table `direct_messages` (direction `to_parent` | `from_student`, sender_teacher_id, body). Existing rows get the safe defaults. The model columns also carry `server_default` (needed so migration tests that insert raw SQL into a models-built DB work). **Run `alembic upgrade head` on Supabase (0020-0024 are all unrun).**
- `routers/messages.py` (NEW): `GET /phone-alerts` (teacher), `POST/GET /parent-messages` (teacher; GET lists what was sent, scoped), `GET /parents/messages` (parent), `POST/GET /students/me/inquiries` (student), `GET /student-inquiries` (teacher inbox, scoped). Institute: `GET /institute/phone-alerts`. Platform admin: `POST /admin/institutes/{id}/phone-alerts` and `POST /admin/freelance-teachers/{id}/phone-alerts` (body `{enabled}`; an institute's teacher is 404 on the freelancer route); `/admin/institutes` and `/admin/freelance-teachers` rows now include `phone_alerts_enabled`.
- `AnnouncementCreate.priority` ("normal" default, anything else 422) and `AnnouncementOut.priority`; set on both `POST /announcements` and `POST /institute/announcements`.
- `services/events.py`: `phone_alerts_on`, `important_notice_posted` (background task, only for important, only when the switch is on, one `notification_logs` row per phone with template `important_notice`), `teacher_message_sent` (template `teacher_message`). `services/inapp.py`: `teacher_message`, `student_inquiry`. `services/cleanup.py`: deleting a student removes their direct messages; removing a teacher clears only the sender link (the message stays).
- Rate-limit settings: `rate_limit_student_inquiry_per_min` (5), `rate_limit_teacher_message_per_min` (20).
- Frontend: `components/PriorityPicker.tsx` (+ `ImportantBadge`), `components/TeacherMessages.tsx` (teacher dashboard: "Message a parent" + "Student messages"), priority picker on the teacher and institute-admin announcement forms (the hint says what will really happen given the switch), "Important" badge in all four announcement lists, student "Message your teacher" section (`#contact`, new sidebar link), parent "Messages from teachers" in the contact section, platform-admin On/Off toggle (with confirm) in both directory tables.

### Verified / NOT verified
- Tests first: `tests/test_b6_messaging.py` (30) + `tests/test_migration_0024.py` (1). Head assertions in `test_migration_0019/0022/0023` moved to 0024. Full backend suite: **305 passed** (was 274: +30 B6, +1 migration 0024). `tsc --noEmit` and `vite build` clean.
- **Two of my own draft tests were tightened** (not the code): they counted every log/send containing the notice title, which also caught the EXISTING phone notice to the institute's teachers (`admin_announcement_staff`, unchanged). They now count only `important_notice` sends.
- Mutation checks, each made a test fail and was restored: switch ignored; teacher message not scoped; parent with a login also phoned; inquiry to every teacher of the institute; teacher inbox not scoped; freelancer route accepting an institute teacher; "important only" gate (needs BOTH the route gate and the event gate removed, it is enforced twice).
- Real browser (`scripts/e2e/b6_seed.py`, `b6_check.py`; real API + built frontend, SQLite): switch OFF -> important notice sends 0 phones and the form hint says so; platform admin turns it ON; important notice -> 4 phone sends, a normal notice -> 0; teacher to a no-login parent -> 1 phone send, to a parent with a login -> 0; student inquiry reaches the teacher; parent sees the message and the Important badge; student and parent at 390 px dark, no sideways scroll. Only 4xx: `/billing/me` 403 (harness artifact, see earlier sections).
- NOT verified: Postgres, real WhatsApp/SMS delivery, real device, screen reader.

### Things the owner must know
- **Quota / Rs 0.40 is NOT enforced anywhere.** Nothing in the code counts a monthly quota or bills extras yet; `notification_logs` is only an audit trail. Important notices log one row per phone send, so that table is what quota/extras billing will have to count; normal notices and in-app rows never create a log row. Until quota exists, turning the switch ON means unlimited phone sends for that account.
- **WhatsApp templates:** the new templates `important_notice` and `teacher_message` must be created and approved in Meta Business Manager. Like the existing events, the code sends them with no template variables (SMS fallback carries the full text); that existing pattern was kept.
- Turning the switch on/off is not written to `AdminAuditLog` (that table is keyed by subscription). Easy to add if wanted.
- Teachers see only what is in their scope; an institute admin does not receive student inquiries.

### Gap audit status
DONE: A1, A2, B3, B4, B5, B6, B7, C8, C9, C10, C12.
OPEN: **C11** super admin cannot see fees or per-institute subscription details (`routers/admin.py`, `/admin` UI; SQL COUNT/GROUP BY, never load rows; keep freelancers and institutes separate).
Carried forward: migrations 0020-0024 not yet run on Supabase; quota / extra-message billing (new, see above); upgrade findings 1-5 (switch_renewal fallback first); file uploads publicly reachable; parent PIN lockout and OTP cost abuse; real-device pass; `ENFORCEMENT_START`; Phase 5 go-live items; F4f, F7, F10, code-splitting, Backend 9, shared list-error state.


## Follow-up session: gap audit C11 (super admin money view), 2026-11-06
Asked: "go" on C11. No schema change (head stays **0024**; the Supabase list is 0020-0024). Standing rules followed: tests first (shown failing: 9 failed, 2 passed), mutation checks, real-browser run, three deliverables (zip, this file, `ui-c11-admin-fees-preview.html`).

### What the platform admin can now see (per institute and per freelance teacher, read-only)
`GET /admin/institutes` and `GET /admin/freelance-teachers` rows gain three additive blocks (old fields unchanged):
- `subscription`: `{subscription_id, plan, billing_cycle, status, access_state, current_period_end, cancel_at_period_end, admin_banned}`, or **null = no subscription row = free plan** (the UI says "Free (no subscription)"). No Razorpay ids.
- `paid_to_wandor`: `{base_paise, gst_paise}` = lifetime invoices that account has paid US (zeros, never missing).
- `student_fees`: `{billed_paise, collected_paise, outstanding_paise, unpaid_count, overdue_count}` for that account's STUDENTS. `collected` = `fee_payments` with status "paid" minus refunds (a pending Razorpay attempt is not money); `outstanding` = still owed on fees that are not paid (never negative); `overdue` = unpaid and past due date. Integer paise (fee_records keep rupee floats, converted with round(x*100)).
- Implementation: `_money_blocks` in `routers/admin.py`: one grouped SQL query per block for the ids on the page (SUM/COUNT/GROUP BY, never row loading); a test proves the query count does not grow with the number of fees. Institutes group students by `institute_id`; freelancers by `teacher_id` AND `institute_id IS NULL`, so a student never counts for both (tested with a stray-teacher_id student).
- UI (`pages/AdminDashboard.tsx` directory tables): new columns Subscription / Paid to Wandor / Student fees on both tables. A past-due account whose period has ended says "Period ended <date>", not "Renews".

### Verified / NOT verified
- `tests/test_c11_admin_fees.py` (12 tests). Full backend suite: **317 passed** (was 305: +12 C11). `tsc --noEmit` and `vite build` clean.
- Mutation checks, each made a test fail and was restored: pending payments counted as collected; refunds ignored; freelancer fees including institute students; overdue ignoring the due date; subscription block always null. A sixth (outstanding counting paid fees) first SURVIVED, which exposed a real gap (an older fee marked paid with `amount_paid` 0/NULL), so a test for that was added and the mutant is now caught.
- Real browser (`scripts/e2e/c11_seed.py`, `c11_check.py`; real API + built frontend): the five seeded accounts show exactly the expected numbers (e.g. Bright Minds Pro yearly, cancels, Rs 1,500 + 270 GST paid, Rs 1,200 of 1,800 collected, Rs 600 owed, 2 unpaid, 1 overdue); no sideways scroll at 1280 or at 390 px dark; no 4xx.
- NOT verified: Postgres, a real device, large data volumes (the aggregates are indexed on foreign keys only; fine at current scale, check the plan if an institute has hundreds of thousands of fees), screen reader.

### Known limits (not asked, not built)
- The admin sees TOTALS per account only, not which student owes what (owner default, less sensitive). Per-student drill-down would be a new endpoint.
- Directory rows are paged (limit 100 default, 500 max); there is no platform-wide "all student fees" total tile.
- A fee's `amount_due` is a float in rupees; very large or fractional-paise amounts are rounded to the nearest paisa.

### Gap audit status
**ALL DONE:** A1, A2, B3, B4, B5, B6, B7, C8, C9, C10, C11, C12.
Carried forward: migrations 0020-0024 not yet run on Supabase; quota / extra-message (Rs 0.40) billing not built (see the B6 section); WhatsApp templates `important_notice` and `teacher_message` to be approved in Meta; upgrade findings 1-5 (switch_renewal fallback first); file uploads publicly reachable; parent PIN lockout and OTP cost abuse; real-device pass; `ENFORCEMENT_START`; Phase 5 go-live items; F4f, F7, F10, code-splitting, Backend 9, shared list-error state.


## Security hardening: private uploads, PIN lockout, OTP cost caps (2026-11-06)
Owner said "first so these" about the three open weak spots (uploads, parent PIN lockout, OTP cost abuse). Migration head is now **0025**.

### What changed
**Uploads (Backend 1+3).** `/uploads` is no longer a public static mount.
- DB keeps a plain reference `/uploads/<uuid>.<pdf|png|jpg>` on both backends (never a public URL). `services/storage.py` `signed_url()` turns it into an expiring link (`UPLOAD_URL_TTL_SECONDS`, default 3600) on the way OUT: local = `GET /uploads/{name}?exp=&sig=` (HMAC, key derived from JWT_SECRET, strict uuid.ext name pattern, nosniff, private cache); s3 = presigned GET URL. S3 objects are saved with no ACL and a ContentType; the bucket must be PRIVATE.
- Signed on output: test `document_url` in `/tests/{id}/start`, and `photo_url` in the three profile schemas (`UploadUrlOut`). `UploadOut` gains `signed_url`; `url` stays the plain reference. `TestCreateDocument.document_url` strips `?exp=&sig=` so a pasted signed link is stored plain.
- Frontend: `uploadProfilePhoto` returns `signed_url`; `MyProfile` wraps the photo `src` in `resolveApiUrl`.
- New env: `S3_REGION`, `UPLOAD_URL_TTL_SECONDS`. `S3_PUBLIC_BASE_URL` is ignored now. Startup logs a warning if storage is local with a non-SQLite DB (disk is lost on redeploy).

**PIN lockout (Backend 5).** `services/lockout.py` + table `auth_lockouts` (migration 0025, model `AuthLockout`). Per PHONE (not account, so unknown numbers behave the same and institute_id/student_id can't dodge it). The try is counted BEFORE the secret is checked with an atomic increment, so parallel guesses can't all pass. 5 tries per 15 min window, then locked 15 min, doubling per repeat up to 24 h (`PIN_*` settings, 0 = off). Right secret clears it; teacher/admin `set-password` / `set-parent-pin` (4 endpoints) and a student's OTP password reset clear it too. Scopes `parent_pin` and `student_login` are separate. Applies via `_resolve_student`. Teacher/institute logins are NOT covered.

**OTP cost (Backend 6).** `routers/auth.py` `_otp_may_be_sent`: cooldown now counts ANY code made in the last 60 s (old check ignored consumed codes, so burning one with 5 wrong guesses allowed an instant free resend); max 5 codes/phone/hour; max 1000/24 h in total (`OTP_MAX_PER_DAY_TOTAL`, logs a warning when hit; a sustained attack can block real users until it eases); only 10-digit Indian mobiles (`OTP_INDIAN_NUMBERS_ONLY`). `rate_limit_otp_per_min` (5/IP) on teacher-signup, institute-signup, password-reset/request; the two signup/verify endpoints use the login limit.

### Verified
- `tests/test_security_hardening.py` (23 tests, written first and failing) and `tests/test_migration_0025.py`. 17 mutations (each guard broken on purpose) were all caught.
- Real uvicorn + curl: unsigned upload URL 403, signed 200 with nosniff/private headers, `/uploads/` listing 404; 5 wrong parent PINs then 429 even for the right PIN; 3 signups to one phone = 1 OTP row, a UK number = none; 5th signup from one IP in a minute = 429.
- Older migration tests (0019, 0022, 0023, 0024) updated for the new head. `test_c11_admin_fees` was flaky (list endpoint returns 100 rows ordered by name then random id; all test teachers are named "T", so it failed at random once >100 freelancers existed); its `_rows` helper now asks for `limit=500`. Proven with a probe test.
- `tsc --noEmit` and `vite build` clean. Full backend suite: 341 passed (8m13s).

### NOT verified
Postgres (the 0025 migration and the atomic counter ran on SQLite only); presigned links against Supabase Storage / R2 (use one real link after setup); a real browser (only the photo preview changed); real WhatsApp/SMS delivery.

### Known limits / found, not fixed
- Anyone who knows a phone number can lock that parent out for up to 24 h by guessing wrong; a teacher/admin reset lifts it.
- OTP daily ceiling is global: an attacker could use it up and block real codes. Next step if seen: a per-IP daily cap stored in the DB.
- Per-IP counters are in memory. Set `RATE_LIMIT_TRUST_FORWARDED_FOR=true` behind Render/nginx, or all users share one 5/min OTP bucket.
- **Probable bug, not touched:** phones are stored and sent as bare 10 digits. WhatsApp Cloud API and Twilio normally need `91...` / `+91...`, so OTPs and all other messages may not be delivered. Test one real send; fix is in `services/notify.py`.
- Teacher and institute-admin logins have no per-account lockout. Unverified signups leave junk rows. A 4-digit PIN is still the minimum length.
- Files already on a wiped local disk are gone; nothing to migrate.

### Owner to do
Create a PRIVATE Supabase bucket + S3 key (Storage -> S3 Configuration); set `STORAGE_BACKEND=s3`, `S3_BUCKET`, `S3_ENDPOINT_URL` (`https://<ref>.storage.supabase.co/storage/v1/s3`), `S3_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`; set `RATE_LIMIT_TRUST_FORWARDED_FOR=true`; run `alembic upgrade head` (0020-0025).

### Gap audit status
**ALL DONE:** A1, A2, B3, B4, B5, B6, B7, C8, C9, C10, C11, C12. Uploads, PIN lockout and OTP cost: DONE (above).
Carried forward: migrations 0020-0025 not yet run on Supabase; Supabase bucket setup (above); phone country-code check; quota / extra-message (Rs 0.40) billing; WhatsApp templates `important_notice` and `teacher_message` in Meta; upgrade findings 1-5; real-device pass; `ENFORCEMENT_START`; Phase 5 go-live; F4f, F7, F10, code-splitting, Backend 9, shared list-error state.


## UI/UX cleanup: roster badge, retry state, code-splitting, F7, F10 (2026-11-07)
Owner asked for the four open UI/UX items ("do these now"). Frontend only; no backend or migration change (head is still 0025).

### What changed
1. **Roster badge.** `ManageStudents`: a student with no classes marked shows a muted "— attendance" badge (aria-label "Attendance: no classes marked yet"), not "0%". Same in the batch analytics list (`— (0/0)`) and the batch average (`—` when nobody has any classes). `StudentDetail` already did this.
2. **Shared "could not load, retry" state.** `components/ListState.tsx` gains `ErrorState` (role="alert", "Try again" button with brief busy feedback) and the `useLoadErrors()` hook (`set(name, failed)`, `failed`, `retry`, `tick`; add `tick` to a load effect's deps to re-run it). It is shown INSTEAD of "No X yet" only when a list is empty AND its load failed; a failed 30 s background refresh never wipes a list that already loaded. Wired into: teacher Dashboard (classes), StudentHome (classes, announcements, fees, tests, results), ParentDashboard (classes, announcements, fees, tests), Payments (fees), ManageStudents (roster), InstituteDashboard (teachers), InstituteStudents (roster). NOT wired (still fail silently): parent/teacher requests lists, ParentInbox announcements, InstituteOversight lists, InstituteClasses batch/teacher dropdown loads, AccessBanner. New screens should use `useLoadErrors` + `ErrorState`.
3. **Route code-splitting.** `main.tsx`: every page except `Landing` and `RoleSelect` is a lazy chunk (`lazyWithRetry`) under one `Suspense` with a plain "Loading…" fallback. Entry bundle 475 KB -> 252 KB (gzip 136 -> 82 KB). If a chunk fails to load (offline, or the site was redeployed and the old file is gone) it reloads ONCE (sessionStorage flag `wandor_chunk_reload`), then falls through to the ErrorBoundary instead of looping.
4. **F7 paise vs rupees.** `lib/money.ts`: `rupeesToPaise`, `paiseToRupees`, `inrRupees`, `inrRupeesFixed`, `parseRupeesToPaise`. `PayableFees` now compares and subtracts in whole paise and parses a typed part-payment digit by digit (`"10.555"` is refused with a clear message; `"19.99"` is exactly 1999). The API contract is unchanged (part-payment `amount` is still sent as rupees, now built from integer paise). The three duplicate `inr` formatters (PayableFees, Receipt, Payments) use the shared ones; Payments no longer shows up to 3 decimals. The backend already did its maths in integer paise (`int(round(x * 100))`), so no server change.
5. **F10 `any`.** Zero `any` types left (was 79 matches, 56 of them `catch (e: any)`). New `lib/errors.ts` (`errText`, `errDetail`, `errStatus`) replaces 10 hand-rolled copies. This also fixed a latent crash: several screens did `setError(err?.response?.data?.detail || '...')`, which puts an ARRAY into state on a 422 validation error and breaks rendering; `errText` always returns a string. Typed: `AttemptPayload` (mcq | document union) for `startTestAttempt`, `ClassAttendanceRow`, the Razorpay Checkout object, `asChoiceError`.
6. **Lockout message on login (follow-up to the security work).** `ParentLogin` and `StudentLogin` showed "wait a minute" for ANY 429. They now show the server's text, so a locked parent sees "Try again in 15 minutes, or ask your teacher to reset it".

### Verified
`tsc --noEmit` and `vite build` clean. Real headless Chromium on a 390 px viewport against a real uvicorn + SQLite: roster shows "— ATTENDANCE" for two students with no classes; with `/students` blocked the screen shows "Could not load your students. Check your connection and try again." (no "No students yet"), and after unblocking, "Try again" shows the roster; the entry route loads only the single index chunk, `/schedule` pulls its own `ScheduleClass` chunk; no page errors. `parseRupeesToPaise` / `rupeesToPaise` checked with 14 cases in node (3 decimals, text, negatives, `15.1 - 5.05`).

### NOT verified
Real phone, screen reader, Postgres, and any payment flow end to end (the PayableFees change is untested against live Razorpay; the part-payment path was only type-checked and the helpers unit-checked). The retry state was exercised on the roster only, not on every wired screen. No frontend unit-test suite exists (backend: 341 passed, unchanged by this work).

### Still open
Backend 9, F4f iframe sandbox, the unwired lists in item 2, institute dashboard follow-ups, and everything under "Carried forward" in the section above.


## UX / user-flow fixes: silent lists, country code, honest OTP, paper link, lockouts (2026-11-07)
Owner asked for six items from the "fixable now" list. Backend + frontend. No migration (head still 0025). Backend suite: **355 passed** (341 + new `tests/test_ux_flow_fixes.py`; one old test updated, see 3).

### What changed
1. **Retry state on the remaining silent lists** (`ErrorState` instead of a blank / "No X yet"; shown only when the list is empty AND its load failed): teacher parent-messages inbox + teacher announcements (`ParentInbox`; `Dashboard` passes `loadFailed`), `TeacherMessages` (sent, student messages, student dropdown), parent dashboard "Your messages & requests" and "Messages from teachers", `InstituteOversight` (teacher activity, parent messages, announcements), `InstituteClasses` (timetable, tests list). Dropdowns that would silently offer only "All" (batches in announcement forms, the institute-classes batch/teacher filters, the TeacherMessages student picker) now show a note with "Try again". `AccessBanner` retries quietly (every 20 s, up to 5 times) because a failed check would hide a lapsed plan. Still no retry: nothing known; new screens should use `useLoadErrors` + `ErrorState`.
2. **Country code on sends** (`services/notify.py`): phones are stored as bare digits, so `international_digits()` prefixes `DEFAULT_COUNTRY_CODE` ("91", new setting) onto any 10-digit number for the WhatsApp Cloud API `to` field, and `sms_number()` returns `+<digits>` for Twilio. Other lengths are left as they are (assumed already international). NOT verified against real Meta / Twilio: send one real message.
3. **Honest OTP screens.** Non-Indian numbers are now refused up front with 400 ("We can only send codes to Indian mobile numbers...") on teacher signup, institute signup and password-reset request, BEFORE any row is created (no junk unverified accounts). `_send_otp` returns why no code was sent; `SignupPending` gains `sent: bool` and a truthful `message` (cooldown / hourly cap / daily cap). The login 403 for an unverified phone only says "We've sent a new code" when one really went out. The signup screens switch the label to "Enter the 6-digit code for ..." and show the reason in red when `sent` is false. Password reset deliberately stays ONE generic answer for every account/cooldown state (so it can't reveal which numbers have accounts); its wording now says to wait a minute or ask your teacher/institute. The old test "non-Indian numbers return 200" now expects 400.
4. **Signed paper link expiry (`TakeTest`).** A locked test can run longer than the 1-hour link. The page reads the expiry from the link (`exp=` or `X-Amz-Date`+`X-Amz-Expires`), and renews it 5 min before it ends (45 min fallback), when the student returns to the tab near expiry, and via a "Paper not showing? Reload it" button. Renewal calls `startTestAttempt` again, which RESUMES the open attempt (same attempt id, same clock); a response for a different attempt is ignored; a failed renewal keeps the old paper and says so.
5. **Lockout message + path.** `lockout._locked_error` now takes the scope: parents are told to "ask your child's teacher to reset the PIN", students "ask your teacher", teachers and institute owners get "tap Forgot password". 
6. **Teacher and institute-owner login lockout.** Same counter as parent/student (`TEACHER_LOGIN`, `INSTITUTE_LOGIN` scopes, per phone, counted before the check, 5 tries / 15 min, doubling). A right password clears it. The forgot-password OTP confirm lifts it at once (`lockout.clear_staff`). Login screens show the server's 429 text. Platform-admin login (`/admin/login`) is NOT covered.

### Verified
`tsc` and `vite build` clean (entry 252 KB, unchanged). Headless Chromium at 390 px against a real uvicorn + SQLite: non-Indian signup shows the clear error and stays on the form; signup then immediate login lands on the code screen with the "code was just sent... already have a code" notice (no false "sent"); 6th wrong teacher login shows the lockout text with the Forgot-password hint; teacher inbox with `/parent-requests` blocked shows "Could not load parent messages." and "Try again" recovers it; the paper link (TTL set to 330 s) renewed itself automatically ~30 s in and on the manual button (same attempt, 3 start calls), and a blocked renewal shows the error and keeps the paper; zero page errors.

### NOT verified
Real WhatsApp/Twilio delivery with the new numbers; Postgres; a real phone and screen reader; the retry state on the parent/institute screens (only the teacher inbox was driven in the browser; the rest are type-checked and follow the same pattern); a real browser PDF viewer (headless Chromium doesn't render PDFs, so the iframe was blank in screenshots); Supabase signed links' `X-Amz-*` expiry parsing (written from the S3 presign format, not run against Supabase).

### Known limits
- Anyone who knows a teacher's or institute owner's phone can lock them out of login for up to 24 h by guessing wrong; Forgot password (needs the phone) is the way back in, and a phone past the OTP caps can't get a code. `/admin/login` has no lockout.
- Password-reset keeps the generic reply, so a person past the cooldown/cap is only told to "wait a minute".
- The signup screens have no "resend" button; re-submitting the form (or logging in) asks for a new code once the cooldown passes.

### Still open
Backend 9 (tokens in localStorage), F4f iframe sandbox (test the PDF viewer on a real phone first), students cannot message teachers / teachers cannot message one parent by phone, timetable is a list not a week grid, and everything under "Carried forward" in the security section (migrations 0020-0025, bucket + env vars, templates, quota billing, Phase 5, real-device pass).


## Audit items 7, 8, 9: student/teacher messages, admin week grid + schedule a class, teacher notices by phone (2026-11-07)
Owner pasted the audit's "missing features" 7-9 and "needs a device / your decision" 10-12 and said "do these now". Backend + frontend. **No migration (head is still 0025).** Backend suite: **370 passed** (355 + 15 new in `tests/test_gap_7_8_replies_and_admin_schedule.py`). `tsc --noEmit` and `vite build` clean (entry chunk 252 KB, unchanged).

### What the audit text got wrong (read this first)
Items 7 and 9 were written as if messaging did not exist. It does (B6, 2026-11-06): a student can already send teachers a "please contact me" inquiry, a teacher can already message ONE parent, and important announcements (teacher or admin) already go to students' and parents' phones when the account's phone switch is on. What really was missing was the reply direction, so that is what 7 builds. Item 9 needed no code (below).

### 7. Teacher -> one student (the missing half of messaging)
- `routers/messages.py`: `POST /student-messages` (teacher; `{student_id, body}`, same `teacher_scope` as teacher -> parent, same rate limit), `GET /student-messages` (what the teacher sent, scoped, optional `?student_id=`), `GET /students/me/messages` (student's inbox). Stored as `DirectMessage` direction `to_student` (direction is a plain string, so no migration). `_out` shows the teacher's name for `to_parent` and `to_student`.
- `services/inapp.py`: `teacher_message_student` (kind `teacher_message_student`, link `/home#contact`). **In-app only, never a phone message, regardless of the phone switch** (same cost rule as student inquiries). The parent is not copied.
- A student's own inquiries and teacher -> parent messages never show up in "messages from teachers" (tested).
- Frontend: `TeacherMessages` has a "Send to" choice (parent / the student) and each student inquiry has "Reply to <name>" (switches to student mode, preselects them, focuses the box). `StudentHome` shows "<teacher> wrote" cards at the top of the existing "Message your teacher" section (`#contact`). Client fns: `sendStudentMessage`, `listSentStudentMessages`, `myMessagesFromTeachers`.
- Not built: a student replying to that message inside a thread (they still send a new inquiry); a parent <-> student link; admin as a sender or recipient.

### 8. Institute admin: week grid + schedule a class
- `routers/institute.py`: `POST /institute/classes` (admin; `InstituteClassCreate` = batch_id, subject, start_time, end_time, optional teacher_id). Batch must be the institute's (404 otherwise). A teacher, when given, must belong to the institute AND be assigned to that batch (400 "not assigned to this batch"), because an unassigned institute teacher could not see or mark the class. Returns an `InstituteClassRow`. Messages: students + parents in-app (`class_scheduled`) and the existing phone send (`classes._notify_batch`), the class's teacher and the batch's assigned teachers in-app (`class_changed_by_admin`, title "Admin scheduled ..."), the admin is not told about their own action. Move / cancel / attendance reuse the B5 routes unchanged.
- Frontend `InstituteClasses`: Week | List toggle (week is the default). Week = Monday..Sunday, 7 day columns (2 columns under 900 px, 1 under 560 px), Prev / This week / Next, today outlined, each class a button (status colour, cancelled struck through); click opens a detail panel with Attendance / Move / Cancel, using the same forms as the list (extracted into `renderAtt` / `renderMove` / `renderCancel`). The week asks the API for exactly that week's local dates; the List keeps the free From/To range (92-day cap). "Schedule a class" form: batch, teacher (only teachers assigned to that batch are offered), subject, start (end auto-fills +1 h), end; after saving the grid jumps to the week the class landed in. CSS appended to `components/institute-dash.css` (`ic-week`, `ic-day`, `ic-slot`, `ic-seg`, `ic-sched`, ...).
- Not built (not asked): clash / double-booking warning for a teacher or batch, recurring classes, drag to move, admin editing a class' subject or teacher after creating it, a month view. The grid shows at most 300 classes per week (API cap) and says so.

### 9. Teacher announcements and phones: NO CODE CHANGE, on purpose
`POST /announcements` already calls `events.important_notice_posted` (`routers/communications.py`). A teacher's notice reaches students' and parents' phones when BOTH (a) the teacher ticks "Important" and (b) the account's phone switch is on (institute: `Institute.phone_alerts_enabled`; freelancer: `Teacher.phone_alerts_enabled`; only the platform admin can flip it, default OFF). Normal notices stay in-app. That is the owner's B6 rule ("do not re-ask"), made so because phone sends cost money and **quota / Rs 0.40 extras billing is still not built**. Existing tests cover it (`test_b6_messaging.py::test_important_teacher_notice_uses_the_institute_switch_and_only_their_batch`, `test_freelancer_notice_uses_their_own_switch`, all green). If the owner really wants every teacher notice on phones, that is a one-line default change plus a decision about who pays; do not do it before quota billing exists.

### Verified / NOT verified
- Tests written first (13 failed, 2 passed), then green. Mutation checks: teacher -> student without `teacher_scope` made `test_teacher_cannot_message_a_student_outside_their_scope` fail (restored). Other mutants (admin teacher-assignment check, batch institute filter) are covered by tests but were not mutated by hand.
- Real browser (`scripts/e2e/g78_seed.py`, `g78_check.py`; real API + built frontend, SQLite, headless Chromium): week grid, schedule through the form (student got `class_scheduled`, teacher `class_changed_by_admin`, admin bell empty), only the batch's teachers offered, server refuses an unassigned teacher (400), open a slot and move it, next/this week, list view, 390 px dark no sideways scroll; teacher reply to an inquiry (form switched to student, hint says "never sent to their phone"), student bell + inbox card, student at 390 px dark no sideways scroll. Only 4xx: `/billing/me` 403 (known harness artifact).
- NOT verified: Postgres, a real phone, a screen reader (the grid uses `role=list`, per-day `aria-label`, `aria-pressed` on slots, but nobody has listened to it), a week with hundreds of classes.
- Standalone preview (no server): `ui-g78-week-and-messages-preview.html` (also at the zip root).

### Items 10-12 (the audit's "needs a device or your decision"): NOT done, cannot be done here
- **10 F4f iframe sandbox:** untouched. Whether the sandbox breaks the built-in PDF viewer on some phones can only be seen on a real phone (headless Chromium does not render PDFs). Test on at least one Android Chrome and one iPhone Safari before changing anything.
- **11 Backend 9, tokens in localStorage:** untouched, still accepted. Moving to httpOnly cookies means CORS/CSRF work on the API and the Capacitor app; owner decision.
- **12 Screen reader / real-phone behaviour:** the manual checklist is the only way. Nothing to build.

### Still open
Items 10-12 above, everything under "Carried forward" in the security section (migrations 0020-0025 on Supabase, bucket + env vars, WhatsApp templates incl. `important_notice` and `teacher_message`, quota billing, Phase 5, real-device pass), and the "Not built" lists of items 7 and 8.


---

## Follow-up session: loaders, admin lockout, resend-code, switch_renewal fix (2026-11-07)

**Done (code only; nothing below was run, because this sandbox had no network: no `npm ci`, no pytest):**
- **Loading screen everywhere.** `components/LoadingScreen.tsx` gained an `inline` prop (a small version of the same animated W mark, `.ld-inline` in `loading.css`). Replaced every plain "Loading…" text with it: route `Suspense` fallback (`main.tsx`, full-screen), Receipt, InvoicePage, Billing, TakeTest (full-screen), MyProfile, CreateTest analytics + grading panels, AdminDashboard tables, NotificationBell, and the "Loading your timetable…" card on the teacher and student home screens (inline). Not changed on purpose: the parent dashboard child-name placeholder and buttons that say "Sending…" / "Saving…".
- **Admin login lockout.** `POST /admin/login` now uses `services/lockout.py` with a new `ADMIN_LOGIN` scope (no migration: `auth_lockouts.scope` is a plain string). Same rules as the other logins (5 wrong tries, doubling locks). There is no OTP reset for admins; `scripts/create_platform_admin.py` clears the lock when it resets a password. Test: `test_admin_login_locks_after_repeated_wrong_passwords_and_a_reset_lifts_it`.
- **Resend-code button.** New `POST /auth/signup-resend` (`{role: teacher|institute_admin, phone}`), same cooldown/caps as every other OTP send, sends only to an UNVERIFIED account and answers identically for unknown phones. Frontend: `components/ResendCode.tsx` (60 s countdown) on TeacherSignup and InstituteSignup. Test: `test_signup_resend_only_sends_to_unverified_signups_and_respects_the_cooldown`.
- **Upgrade finding 1 (`switch_renewal`).** The cancel-at-period-end fallback now runs only when Razorpay REFUSED the edit (`BadRequestError`, or text containing "upi" / "cannot be updated"). A timeout / 5xx / rate limit logs `UPGRADE_RENEWAL_RETRY`, leaves `renewal` unset so webhook redelivery retries, and cancels nothing. Test added; the fake in `test_billing_flow.py` now accepts a custom error string. The real UPI error text still needs capturing in the Phase 5 test-mode run.

**First thing next session:** `cd webapp && npm ci && npx tsc --noEmit && npm run build`, then `cd backend && python -m pytest -q`. Fix anything that fails; none of this has been compiled by a type-checker or run.

**Still open (needs you, Supabase, Meta, Razorpay or a phone):** migrations 0020-0025 on Supabase; storage bucket + env vars; Meta templates `important_notice` / `teacher_message`; real WhatsApp + SMS send; `ENFORCEMENT_START`; live part-payment test; Rs 0.40 extra-message billing (not built); upgrade findings 2-5; F4f iframe sandbox; Backend 9 token storage decision; real-phone + screen-reader pass.


## Follow-up session: Claude (documentation set, 2026-11-07)

**Asked:** "check and update the docs part": this project had no documentation (only `docs/superpowers/`), so a full set was added to match the code as it is (head 0025, 166 endpoints, 26 tables, four roles). No migration, no behaviour change.

**What changed**
- New `docs/` (index in `docs/README.md`): architecture, code guide, developer setup, testing, deployment, operations runbooks, security, business rules, database and API guides, 17 ADRs (0001 to 0017), `docs/postmortems/`. `CHANGELOG.md` added; `README.md` rewritten (its old text described a skeleton, an LLM that is not used, and wrong test commands).
- `docs/reference/*` is **generated** by new `backend/scripts/gen_docs.py` (database ERD and tables, every endpoint with who may call it, OpenAPI, every setting). `python -m scripts.gen_docs --check` fails if a file drifts, and refuses to run if a setting in `database.py` has no description in the script, so new settings must be documented.
- `requirements-dev.txt` added (`-r requirements.txt` + pytest).
- Small code-comment fixes only: `FEE_REMINDER_HOUR` comment now says UTC (the scheduler is UTC; the old comment said server-local), and the `AuthLockout` docstring lists all five scopes.
- `.gitignore` now ignores keystores, `google-services.json` and Firebase keys, and no longer ignores `webapp/android/` (the project will hold the plugin and manifest edits once generated; build output stays ignored). The stray `backend/.envdeactivate` line was removed.

**Verified:** `npx tsc --noEmit` and `npm run build` clean (this fixes the "never compiled" worry from the last session). Backend suite: 373 tests collected; the first full run showed no failure in its first 304 tests and then ended without a summary (cause unknown), so the remaining five files (75 tests) were re-run on their own and all passed. `gen_docs --check` clean; every doc link and anchor resolves; every mermaid diagram renders.

**NOT verified:** Postgres, migrations 0020 to 0025 on Supabase, a real phone, real Razorpay/WhatsApp/SMS/S3. Docs describe what the code does, not what a live provider does.

**Found while documenting (not fixed):** the daily fee-reminder job logs nothing, so you cannot tell from logs whether it ran; no privacy policy or terms page exists; the Android project and the push work built earlier in a separate zip are **not in this project line** (docs say so).

**Keep docs current:** change code, change the page, run `python -m scripts.gen_docs` and commit `docs/reference/*`.
