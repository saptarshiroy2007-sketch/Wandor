# Changelog

**Audience:** developers, founders, support. **Owner:** lead developer.
Format: [Keep a Changelog](https://keepachangelog.com). Add a line under **Unreleased** with every user-visible or operational change; at release, rename it to the version and date. Nothing has been released to customers yet, so there are no version numbers. Dates and detail come from HANDOFF.md, which stays the full engineering log.

## Unreleased

### Added
- **Documentation set** under `docs/`, with references generated from the code (`python -m scripts.gen_docs`, checked with `--check`).
- Roles plan: institute teachers see only their assigned batches and no money; institute admin oversight (per-teacher activity, parent inbox, announcements); super-admin directory of institutes and freelancers with student counts, subscription, paid-to-Wandor and student-fee totals (2026-11-03 to 11-06).
- Institute admin: fees, student management, batch rename/delete, timetable with week grid, schedule / move / cancel a class, test list and delete.
- In-app notification centre (the bell) for teacher, student, parent and institute admin. Migration **0023**.
- Messaging: announcement priority, per-account phone-alert switch (default off, founder only), teacher to one parent, teacher to one student, student "contact me" inquiries. Migration **0024**.
- Parent dashboard: announcements, message the teacher, request a meeting, progress-report PDF, class schedule. Migration **0020**. Late attendance mark, migration **0021**.
- Security hardening: private uploads with expiring signed links; per-phone lockout for parent, student, teacher, institute and founder logins (migration **0025**); OTP cost caps (per phone per hour, daily total, Indian numbers only); resend-code on both signup screens; `CORS_ORIGINS` and `RATE_LIMIT_TRUST_FORWARDED_FOR` settings.
- Country code (`DEFAULT_COUNTRY_CODE`) added to phone numbers when sending WhatsApp/SMS.
- Animated loading screens everywhere; shared "could not load, retry" state; route code-splitting; paise-exact money parsing; no `any` types in the web app.
- Redesigned public landing page and `/enter` role picker, redesigned dashboards, dark-mode toggle on the founder pages.

### Changed
- `teachers.is_owner` removed (migration **0022**): a former owner-teacher keeps their account but sees no batches until the institute admin assigns them.
- The admin parent-inbox response is now `{items, total, limit, offset}` (was a plain list).
- Upload URLs are no longer public; `S3_PUBLIC_BASE_URL` is ignored.
- A failed renewal switch no longer cancels a customer on a timeout or server error; it only falls back when Razorpay actually refuses the edit.
- `FEE_REMINDER_HOUR` is documented (and the code comment corrected) as **UTC**.

### Fixed
- Corrected a bad `alembic stamp` that left a database labelled 0019 over a 0009 schema (sign-up and login 500s). Runbook: [docs/operations.md](docs/operations.md#recovering-from-a-failed-or-mislabelled-migration).

### Known gaps
See "Not verified" and "Not built" in [README.md](README.md#where-things-stand) and the open lists at the end of HANDOFF.md.

## 2026-10-25 to 2026-10-23: Platform admin and account lifecycle

### Added
- Founder panel (`/admin-login`, `/admin`): paying / total / gained / revenue numbers, account list, ban, lift ban, extend grace, audit log. Migration **0019**.
- Access lifecycle: paid period ends, 3-day buffer, 15-day limited grace, ban; `ENFORCEMENT_START` switches it on.
- Lock screens for banned accounts; paying restores access. `scripts/create_platform_admin.py`.

### Fixed
- Every account now gets a Subscription row (migration backfill and `start_trial`); `grace_until` is cleared when a payment reactivates a subscription; an open test attempt can be resumed during grace; the admin "paying" headline matches the account list.

## 2026-10-23: Baseline after the QA fix pass

Billing (Razorpay Subscriptions, GST invoices, prorated upgrade), student fee payments (Razorpay Route, ledger, receipts, refunds), parent login, students router, uploads, attendance, migrations 0001 to 0018, and the fixes recorded in HANDOFF.md.
