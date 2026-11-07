# Testing guide

**Audience:** developers and whoever signs off a release. **Owner:** lead developer.

## 1. Strategy

Wandor moves other people's money and locks accounts, so the backend rules are tested hard and the UI is checked by hand against a short script.

| Layer | How | Status |
|---|---|---|
| Backend rules (billing, ledger, access lifecycle, admin, role scoping, messaging, notifications, lockouts, uploads) | Automated, pytest, `fastapi.testclient`, throwaway SQLite, **fake Razorpay and fake WhatsApp/SMS** (no network, no keys) | **373 tests** collected (see the status line below) |
| Migrations | Automated: build a DB, run Alembic, compare schema to models, downgrade and re-upgrade | 0015, 0016, 0017, 0019, 0022, 0023, 0024, 0025 (0018, 0020, 0021 have no dedicated test) |
| Postgres parity | Same suite with `TEST_DATABASE_URL=postgresql+psycopg://...`; plus `alembic upgrade head` on an empty Postgres | Run before each release |
| Web UI | Type-check and build, plus the real-browser scripts in `scripts/e2e/` (manual, not in CI), plus the checklist in section 5 | No automated UI tests |
| Android app | Manual, on a real phone, section 6 | **The Android project does not exist yet** |
| Real integrations (Razorpay, WhatsApp, Twilio, an S3 bucket) | Manual in each provider's **test mode** | **Not yet tested end to end** |

## 2. Running the automated suite

```
cd backend
pip install -r requirements-dev.txt
python -m pytest tests -q                  # all, about 6 to 8 minutes (run it in the background and tail a log)
python -m pytest tests/test_access.py -q   # one file
python -m pytest tests -q -k grace         # by name
```

Most files can also run as a script (`python -m tests.test_billing_flow`). The test modules set their own environment (a temp SQLite database, test Razorpay keys, `JWT_SECRET`) **before** importing `app`, because `Settings()` reads the environment at import. Do not import `app.*` above those lines.

## 3. What each file covers

| File | Tests | Covers |
|---|---|---|
| `test_billing_flow.py` | 75 | Plans and trials, subscribing, webhooks (signature, replay, ordering), invoices and GST, upgrades and proration (including the renewal-switch fallback), the fee ledger (online, manual, partial, duplicate, refund), parent payments, rate limiting, fee reminders and notices. Also holds the helpers other files reuse |
| `test_access.py` | 19 | The lifecycle maths (buffer, grace, ban, extension, admin ban, payment restores), which routes are guarded, the 402/403 contracts and headers |
| `test_admin.py` | 24 | Founder login and token isolation in both directions, stats, account list reconciliation, extend grace, ban/lift, audit log, the CLI script, the admin login lockout and its reset |
| `test_admin_directory.py` | 6 | Founder directory of institutes and freelancers: counts via SQL, freelancers never mixed with institutes, query count does not grow |
| `test_c11_admin_fees.py` | 12 | Founder money view: subscription block, paid to Wandor, student fees billed/collected/outstanding/overdue |
| `test_roles_scoping.py` | 15 | **Institute teacher scoping**: other batches invisible across every read path, 403 on money and structure, freelancers unchanged, reassignment takes effect at once |
| `test_roles_oversight.py` | 9 | Institute admin: per-teacher activity, the parent inbox (paged), replying |
| `test_b5_admin_classes.py` | 19 | Institute admin on classes: timetable, cancel, reschedule, class attendance, test list and delete |
| `test_b6_messaging.py` | 30 | Announcement priority, the phone-alert switch (and who may flip it), teacher to parent, student inquiries, rate limits |
| `test_b7_teacher_announcements.py` | 6 | Institute teachers see admin notices for their batches |
| `test_gap_7_8_replies_and_admin_schedule.py` | 15 | Teacher to student replies, the admin scheduling a class and who is notified |
| `test_notifications_roles.py` | 17 | Who is told what **by phone** for cancellations, parent requests, replies, admin announcements |
| `test_inapp_notifications.py` | 15 | The bell: rows per recipient, parent only with a login, mark read scoped to the caller |
| `test_parent_communication.py` | 12 | Announcements, parent requests, the report PDF |
| `test_student_parent_views.py` | 6 | Students see announcements, parents see the class schedule |
| `test_institute_fees_students.py` | 9 | Institute admin fees and student management |
| `test_institute_overview.py` | 4 | The institute dashboard numbers |
| `test_step2_edit_delete.py` | 15 | Teacher edit student, batch rename/delete, test delete |
| `test_c12_student_late.py` | 1 | Late count on the student's attendance summary |
| `test_security_hardening.py` | 25 | Private uploads (signed links), per-phone lockout, OTP cost caps, signup resend |
| `test_ux_flow_fixes.py` | 14 | Country code on sends, honest OTP responses, staff login lockout |
| `test_review_fixes.py` | 5 | Regressions from the 2026-11-01 review |
| `test_fixes.py` | 11 | Regressions from the first QA pass: bad ids are 404, duplicate cancel, attendance rules, phone and time validation |
| `test_migration_0015/0016/0017.py` | 3 | Those migrations on SQLite (pinned to run up to 0018) |
| `test_migration_0019.py` | 2 | 0019 upgrade, backfill, schema equals models, downgrade and re-upgrade; asserts the head revision |
| `test_migration_0022 / 0023 / 0024 / 0025.py` | 4 | One each: data survives, schema equals models, downgrade and re-upgrade |

**Status.** 373 tests are collected. Counts per file come from `pytest --collect-only`; the pass/fail result of the last full run is recorded in the changelog and at the end of the handoff notes, not here, because it goes stale on the next commit.

## 4. Writing a test

- Use the helpers at the top of `test_billing_flow.py`: `mk_teacher`, `mk_institute`, `mk_student` (they return an id and an auth header), `client`, `SessionLocal`.
- Fake Razorpay is already installed by that module; do not call the network.
- Control time explicitly: pass `now=` to `access_for_subscription` rather than sleeping. Set `settings.enforcement_start` inside the test and restore it.
- A bug fix gets a test that fails on the old code.
- A migration needs an entry in a migration test: pre-state, upgrade, assert, downgrade.
- If you change `models.py`, `test_migration_0019.py` will tell you if the migration chain no longer matches. Its assertion on the head revision (and the ones in `test_migration_0022` to `0025`) must be updated when you add a migration.
- Tests that exercise a rate limit set the limit explicitly with the `_limits(...)` context manager (for example `_limits(rate_limit_payment_per_min=1, rate_limit_enabled=False)`), so look at an existing test before writing one.
- Mutation-check guards that protect permissions: break the guard on purpose and confirm a test fails, then restore it. The earlier sessions did this for scoping, lockouts and the phone-alert gate.

## 5. Manual UI checklist (web, about 20 minutes)

Run against a dev backend with a fresh database.

| # | Flow | Expect |
|---|---|---|
| 1 | Landing `/` logged out; `/enter` picker | Landing renders; four doors; no console errors |
| 2 | Teacher sign up with OTP, log in | Dashboard; trial banner state per `TRIAL_DAYS` |
| 3 | Add a batch and students (one by one, then CSV) | Students listed; parent PIN settable |
| 4 | Schedule a class, reschedule, cancel | Student schedule shows each change; notification log row |
| 5 | Mark attendance, open the batch analytics | Percentages; lowest first |
| 6 | Create an MCQ test; log in as the student; take it | Auto-graded; teacher sees the result |
| 7 | Record a manual fee payment; open the receipt | Ledger and receipt agree |
| 8 | Parent login with the child's phone and PIN | Child's attendance, fees, results only |
| 9 | Institute signup; add a teacher; assign one batch | The teacher sees only that batch's students, classes, tests; no Fees or Billing tab; `/payments` and `/billing` redirect home |
| 9b | Institute admin: Classes page, week grid, schedule a class, move it, cancel it | Students get a bell item; the class's teacher is told; the admin is not told about their own action |
| 9c | Teacher posts an announcement; then an *Important* one; then flip the phone switch in `/admin` | Normal: bell only. Important: bell, plus phones **only after** the switch is on |
| 9d | Student: "Message your teacher"; teacher replies | Teacher's bell shows it; student's bell and inbox show the reply |
| 9e | Five wrong parent PINs, then the right one | 429 with the lock message; a teacher resetting the PIN lifts it |
| 9f | Open a document test as a student | The paper shows; after the link nears expiry it renews or "Reload it" works |
| 10 | Founder login `/admin-login`; ban a throwaway teacher; try to log in as them; lift | Locked screen with the right message; works again after lift |
| 11 | Set `ENFORCEMENT_START` in the past on a staging DB with an expired trial account | Grace banner, attendance/tests paused (402), then ban at the right date |
| 12 | Dark mode toggle in Settings and in the admin | Persists across reload |
| 13 | Slow connection (browser throttling) on login and a dashboard | The animated loader shows; a blocked list shows the retry state, not "No X yet" |
| 14 | Screen reader (NVDA/VoiceOver) through the week grid and the bell | Slots and the bell are announced; **nobody has done this yet** |

## 6. Manual Android checklist (once the app exists)

The Android project has not been generated ([deployment.md](deployment.md#6-android-app)), so none of this has been run.

| # | Flow | Expect |
|---|---|---|
| 1 | Install the debug APK; log in as each role | Dashboards load (backend reachable over HTTPS) |
| 2 | Take a **document** test | "Screen pinned" prompt; Back does nothing; leaving the app is flagged on the attempt |
| 3 | Status bar and notch/gesture areas | Content not hidden behind the system bars |
| 4 | Razorpay Checkout: pay, fail a payment, retry | The fee state follows the webhook |
| 5 | Token expires (or is deleted) | Sent to login |
| 6 | PDF paper inside the app | Shows; if the iframe is blocked on some phones, see the sandbox note in HANDOFF (F4f) |

## 7. Performance, security, regression

- **Performance:** no load test exists. Before a big customer: seed a few thousand students and time the list endpoints and `/admin/accounts`. See the indexing gap in [database.md](database.md#4-indexing).
- **Security:** no formal test report. The automated suite does assert role isolation, tenant scoping, webhook signature checks and founder-token separation. A review checklist is in [security.md](security.md).
- **Regression plan:** the full suite on every change; the manual checklists before each release.

## 8. Coverage

No coverage tool is configured. To measure: `pip install coverage`, `coverage run -m pytest tests -q`, `coverage report -m`. Treat a number as a prompt to look at uncovered *billing and access* code first, not as a target.

## 9. Not yet tested (known gaps)

**Everything on Postgres** (migrations 0020 to 0025 and the atomic lockout counter have only run on SQLite; two simultaneous upgrade/payment requests need a Postgres run because row locking differs); Razorpay against the real test-mode API and a real webhook delivery (including a part payment and an upgrade on a UPI subscription); real WhatsApp/SMS delivery with the `+91` handling; presigned links against Supabase Storage or R2; the Android lock plugin and any real device or screen reader; the daily fee-reminder job firing on schedule; multi-instance behaviour; browsers other than Chromium.

## 10. Suggested CI (not set up yet)

```yaml
# .github/workflows/ci.yml
name: ci
on: [push, pull_request]
jobs:
  backend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r backend/requirements-dev.txt
      - run: cd backend && python -m pytest tests -q
      - run: cd backend && python -m scripts.gen_docs --check
  web:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: 20 }
      - run: cd webapp && npm ci && npx tsc --noEmit && npm run build
```
