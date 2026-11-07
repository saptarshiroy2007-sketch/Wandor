# Database: design, data dictionary and operations

**Audience:** developers and whoever runs the database. **Owner:** lead developer.
The column-by-column reference is **generated** and always matches the code: [reference/database.md](reference/database.md) (26 tables, ERD, enums). This page explains what the data *means* and how it is operated.

## 1. Conventions (apply to every table)

| Convention | Detail |
|---|---|
| IDs | UUID, kept as **strings** in Python (`UUID(as_uuid=False)`). A malformed id in a URL is a 404, not a 500 (`DataError` handler in `main.py`). |
| Timestamps | Naive **UTC** `DateTime`. Never store local time. The API serialises with a trailing `Z`; display zone is `DISPLAY_TIMEZONE` (Asia/Kolkata). See [ADR-0002](adr/0002-utc-timestamps.md). |
| Money | Integer **paise** in the ledger, invoices and Razorpay calls. The legacy fee columns (`fee_records.amount_due`, `amount_paid`) are **rupee `Float`s**; `fee_payments` and the ledger maths are integer paise and convert at the edge. Never use floats for new money columns. |
| Tenancy | Rows belong to an **institute** (`institute_id`) or to an **independent teacher** (`institute_id IS NULL` and `teacher_id = <teacher>`). Every query goes through `app/scoping.py`. See [ADR-0003](adr/0003-tenant-scoping.md). |
| Schema changes | Alembic only (`backend/alembic/versions`). `create_all()` runs for SQLite dev databases and **never** for Postgres. See [ADR-0011](adr/0011-alembic-owns-postgres-schema.md). |
| Deletes | Hard deletes, routed through `services/cleanup.py` so paid fees, attendance and attempts are detached rather than orphaned (Postgres raises on orphaned FKs). |

## 2. Data dictionary: what each table is for

| Table | Purpose | Key facts |
|---|---|---|
| `institutes` | A coaching centre (a paying customer). Has the owner's phone and password, and an optional Razorpay linked account for fee payouts. | `owner_phone` is the institute login (role `institute_admin`). `phone_alerts_enabled` (default off) is the switch for phone messages; only a founder changes it. |
| `teachers` | A teacher. **Freelance** (`institute_id` NULL) or an **institute teacher**. There is no owner-teacher flag any more (migration 0022 removed `is_owner`); the institute's real power is the institute-admin login. | Login is phone + password. `phone_alerts_enabled` is the freelancer's own phone-message switch. `created_at` is NULL for rows that existed before migration 0019. |
| `students` | A learner. Belongs to an institute or to an independent teacher; optionally in a `batch`. Also carries the **parent's** phone and PIN hash, because a parent is not a separate account. | `phone` is unique only within a tenant (siblings/shared phones exist); logins take an optional `student_id`/`institute_id` to disambiguate. |
| `batches` | A named group of students ("Class 10A"), the single canonical name everything else points at. | Renaming a batch renames it everywhere. |
| `teacher_batch_assignments` | **The permission grant for institute teachers**: which batches they may see and work in. Unique per (teacher, batch). | An institute teacher with no rows sees nothing. Freelancers are not affected. Set by the institute admin (`PUT /institute/teachers/{id}/batches`). |
| `class_sessions` | A scheduled class for a batch. | Status `scheduled`/`cancelled`/`completed`; "completed" is derived from the clock, only cancel is stored. |
| `attendance_records` | One present/absent mark per student per class. Marking again overwrites (upsert). | `late` means present but late (always with `present = true`, so percentages are unchanged). Feeds the batch analytics and the dropout-risk list. |
| `tests` | A test: `mcq_auto` (teacher-written multiple choice, auto-graded) or `document_locked` (a PDF/image the student sees pinned, graded by hand). | Despite the name `mcq_auto`, questions are teacher-authored; no LLM generates them. |
| `questions` | MCQ questions with options a-d and the correct option. | |
| `test_attempts` | A student's attempt: start/submit times, answers, score, grading status, and the count of flagged "left the app" events. | One open attempt can resume; submitted attempts are limited by `TEST_MAX_ATTEMPTS`. |
| `fee_records` | A fee a student owes (amount, due date, description). | `amount_paid`, `is_paid`, `paid_at` are a **cache** of `fee_payments`; only `fee_ledger.recompute()` may write them. |
| `fee_payments` | The ledger: every online capture, manual (cash/UPI) payment and refund against a fee. | Idempotent on the Razorpay payment id. |
| `webhook_events` | Razorpay event ids already processed. | Prevents a replayed webhook being applied twice. |
| `subscriptions` | What an institute or independent teacher pays **Wandor**. Exactly one of `institute_id`/`teacher_id` (DB check constraint). | The only place access state is stored from. See [business-rules.md](business-rules.md). |
| `plan_upgrades` | An in-flight or completed "upgrade now" (prorated Order). | |
| `invoices`, `invoice_counters` | GST invoices for subscription charges and the per-financial-year number sequence. | Amounts in paise; numbers consecutive with no gaps. |
| `notification_logs` | One row per WhatsApp/SMS sent (recipient, channel, result): an audit trail, and what phone-message quota billing would have to count (not built). | In-app notifications are not logged here; they live in `notifications`. |
| `otp_codes` | One-time codes for signup verification and password reset. | 10-minute lifetime, 60-second resend cooldown, 5 wrong guesses burn a code. |
| `platform_admins` | Founder logins. Separate table and token role from every customer account. | Created only by the CLI script. |
| `admin_audit_log` | Append-only record of every founder action (ban, lift, extend grace) with old/new values. | Never updated or deleted. |
| `announcements` | A notice for parents and students, posted by a teacher or by the institute admin. `batch_id` empty = whole scope; `priority` is `normal` (in-app only) or `important` (also phones, if the account's switch is on). | Admin notices have `teacher_id` empty. |
| `parent_requests` | A parent's message to the teacher or request for a meeting, with status, reply and who replied. | `institute_id`/`teacher_id` are copied from the student at send time. A reply by the institute admin leaves `replied_by_teacher_id` empty. |
| `direct_messages` | A teacher's message to one parent or one student, and a student's "please contact me" inquiry. Direction is a plain string: `to_parent`, `to_student`, `from_student`. | Deleted with the student; deleting the teacher only clears the sender link. |
| `notifications` | The in-app bell: one row **per recipient** (`recipient_role` + `recipient_id`). A class cancelled for 40 students and their parents is 80 rows. | No foreign key (the id points at three tables); `cleanup` removes a person's rows. **Never pruned** (see retention). Student and parent inboxes are separate though both use the student's id. |
| `auth_lockouts` | Wrong-guess counter per (scope, phone) for logins and PINs. | Scopes: parent PIN, student login, teacher login, institute login, admin login. Throwaway rows, purged opportunistically. |

## 3. Migrations

| Fact | Detail |
|---|---|
| Location / count | `backend/alembic/versions/`, 0001 to 0025, single linear chain. Head: **0025**. |
| Apply | `cd backend && alembic upgrade head` (run it as a release step, before the new code takes traffic). |
| Where am I | `alembic current` vs `alembic heads`. |
| Rule | A migration must work on an **empty Postgres** (`alembic upgrade head` from nothing) and on SQLite. CI-style check: `tests/test_migration_*.py`. |
| Make one | Edit `models.py`, then `alembic revision -m "what changed"`, write `upgrade()` / `downgrade()` by hand (autogenerate is only a starting point; compare with `alembic check`). Keep data backfills idempotent (`NOT EXISTS`-guarded). |
| **Never** | Run `alembic stamp <rev>` to "fix" a failing upgrade unless you have verified the schema already matches that revision. `stamp` only edits the version label. It once left a database labelled 0019 with a 0009 schema and broke every login. |

Notable migrations: **0001** creates enums without double-creating them on Postgres; **0011** makes batch a real entity; **0013-0017** subscriptions, fee routing, the payments ledger, invoices, upgrades; **0018** converts earlier `VARCHAR` id/FK columns to real `uuid` (idempotent, Postgres only) and adds missing foreign keys as `NOT VALID`; **0019** platform admin + access lifecycle (and backfills a free/active subscription row for every account that had none); **0020** announcements and parent requests; **0021** attendance `late`; **0022** drops `teachers.is_owner` (**a former owner-teacher keeps their account but sees no batches until the institute admin assigns them; warn institutes before deploying it**); **0023** `notifications`; **0024** phone-alert switches, announcement priority, `direct_messages`; **0025** `auth_lockouts`.

**Status: 0020 to 0025 have only ever run on SQLite.** Back up, then run them on Supabase and exercise every role before real users arrive ([deployment.md](deployment.md#8-release-procedure)).

### Known drift risk

Before the Postgres guard in `main.py`, `create_all()` built some tables on the production database ahead of Alembic, so Alembic's own `CREATE TABLE` hit `DuplicateTable`. If an upgrade fails like that, do **not** stamp past it: find which objects exist, then either make that migration conditional or stamp only that single revision once you have confirmed the schema matches. See [operations.md](operations.md#recovering-from-a-failed-or-mislabelled-migration).

## 4. Indexing

Declared in the models and listed in [reference/database.md](reference/database.md). What exists today:

| Index | Serves |
|---|---|
| Primary keys and `unique` columns (`subscriptions.razorpay_subscription_id`, `fee_payments.razorpay_payment_id`, `platform_admins.phone`, `institutes.owner_phone`, `teachers.phone`, invoice payment id and number, `auth_lockouts(scope, key)`, `teacher_batch_assignments(teacher_id, batch_id)`) | Lookups by id, idempotency of payments/invoices/webhooks, one lockout row per target |
| `fee_payments.fee_record_id`, `fee_payments.razorpay_order_id` | Ledger per fee; matching a webhook to its order |
| `invoices.subscription_id`, `plan_upgrades.subscription_id` | A subscription's invoices/upgrades |
| `otp_codes.phone` | OTP lookup |
| `admin_audit_log.admin_id`, `.subscription_id` | Audit views |
| `announcements`, `parent_requests`, `direct_messages`: `institute_id`, `teacher_id` (and `student_id` on the last two) | The scoped inboxes |
| `notifications(recipient_role, recipient_id, created_at)` | The bell's unread count and list |
| `teacher_batch_assignments.teacher_id` | "which batches does this teacher have" (runs on almost every institute-teacher request) |

**Honest gap:** the tenant-scoped hot columns have **no explicit index**: `students.institute_id / teacher_id / batch_id`, `batches.institute_id / teacher_id`, `class_sessions.institute_id / teacher_id / start_time`, `attendance_records.class_session_id / student_id`, `fee_records.student_id`, `tests.institute_id / teacher_id`. Postgres does not index foreign keys automatically. This is fine for a few thousand rows; add them (new migration, `CREATE INDEX CONCURRENTLY` on Postgres) when a list endpoint exceeds ~200 ms on real data. First candidates: `students(institute_id, batch_id)`, `class_sessions(institute_id, start_time)`, `attendance_records(class_session_id, student_id)`, `fee_records(student_id)`.

## 5. Retention

No automatic deletion exists today. Recommended policy (decide and then implement):

| Data | Keep | Why |
|---|---|---|
| Invoices, fee payments, webhook events | **8 years** (Indian GST / books retention is generally 6 years; confirm with your accountant) | Legal and reconciliation |
| Admin audit log | indefinitely | Accountability for bans |
| Attendance, test attempts, fee records | while the student exists; removed with the student (`cleanup.delete_student`) | Customer's own records |
| `otp_codes` | delete rows older than 1 day (not implemented). Unverified signups also leave a throwaway account row | No value after expiry |
| `notification_logs` | 12 months | Support lookups |
| `notifications` | **90 days** (not implemented; about two rows per student per class change, so it grows steadily) | Bell history |
| `auth_lockouts` | purged opportunistically | Throwaway |
| Deleted customer | on request, remove the account and its students; keep invoices and ledger rows (legal) | |

## 6. Backup and recovery

| Item | Guidance |
|---|---|
| Automatic backups | Depend on your Supabase plan. **Check the Backups page in the Supabase dashboard** and confirm what your plan actually keeps before relying on it. |
| Manual backup (always works) | `pg_dump "<session-pooler or direct URL>" -Fc -f wandor-YYYYMMDD.dump`. Do this **before every migration**. |
| Restore (to a *new* database first) | `createdb wandor_restore` then `pg_restore -d wandor_restore --no-owner wandor-YYYYMMDD.dump`; verify with `alembic current`, then switch `DATABASE_URL`. |
| Test it | Restore a dump into a scratch database once, now, and confirm the app starts against it. An untested backup is a guess. |
| What a backup does not cover | Uploaded test documents (in object storage / on disk) and Razorpay's own records. |

## 7. Data lineage (where numbers come from)

| Figure | Derived from |
|---|---|
| Fee paid / due / status | `fee_payments` -> `fee_ledger.recompute()` -> cached on `fee_records` |
| Founder revenue (total, week, month) | sum of `invoices` (paise, base and GST shown separately), month = calendar month in Asia/Kolkata |
| Paying accounts | subscriptions on a paid plan that are active or in grace (not banned, not trial), counted per account, not per person |
| Total users / gained this week | counts of teachers, students, institutes (and parents via students); "gained" uses `created_at`, which pre-0019 rows lack |
| Founder directory figures (students per institute, fees billed/collected/outstanding, paid to Wandor) | grouped SQL `COUNT`/`SUM` over `students`, `fee_records`, `fee_payments` (paid minus refunds; pending attempts are not money) and `invoices`, never loaded row by row |
| Attendance % | `attendance_records` per student, summarised per batch (`/attendance/batch/{id}/analytics`, lowest first) |

## 8. Data quality rules

Enforced in code or by constraints: one subscription owner (CHECK); unique Razorpay ids; phone numbers normalised by the `Phone` validator; password >= 8 characters on change; MCQ `correct_option` in a-d; a batch must belong to the caller's scope; GST invoice numbers <= 16 characters; money columns are never negative in the ledger. Phones are stored as **bare digits**; the country code is added only when a message is sent. Known gaps: old login phones stored with `+91` or spaces; teachers/students created before 0019 have no signup date; `tests` has no `created_at` (so "tests created" in the oversight view is all-time).
