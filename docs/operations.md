# Operations

**Audience:** whoever is on call (today: the lead developer and the co-founders). **Owner:** lead developer.
Keep this page private along with [security.md](security.md). Commands run from `backend/` with the production environment loaded.

## 1. What to watch

There is **no monitoring set up yet**. Minimum to add (all free tiers exist):

| Check | How | Alert when |
|---|---|---|
| API alive | Uptime monitor on `GET /health` (every 5 min) | 2 consecutive failures |
| Errors | Host log search for `Traceback` / HTTP 500 | any burst |
| Database | Supabase dashboard: connections, disk, CPU | connections > 80% pool, disk > 80% |
| Payments | Razorpay dashboard: webhook delivery page | any failing deliveries |
| Reminder job | The job logs nothing today (it only returns counts); add a log line of `checked/sent/failed` in `services/fee_reminders.py` | no line for a day, once added |

Suggested service levels (agree with the founders): API available 99% monthly, a payment confirmed within 1 minute of capture, support reply within one working day.

## 2. Routine tasks

| When | Task |
|---|---|
| Daily | Glance at `/admin` dashboard numbers; check webhook deliveries in Razorpay |
| Weekly | Confirm the Supabase backup exists and, monthly, that one restores ([deployment.md](deployment.md#10-disaster-recovery)) |
| Monthly | Review dependency updates and `pip-audit` / `npm audit` |
| Yearly | Rotate secrets; GST invoice records archived |

## 3. Runbooks

### API is down or returning 500s
1. `GET /health`. If it answers, the process is fine and the fault is in a route or the database.
2. Read the latest logs for the traceback.
3. Recent deploy? Roll back ([deployment.md](deployment.md#9-rollback)).
4. Database errors? Check Supabase status and connection count. Restart the API to drop stale connections.
5. Sign-up/login 500 with `column ... does not exist` means the code is ahead of the schema: see the migration runbook below.

### Recovering from a failed or mislabelled migration
Symptoms: `alembic upgrade` fails with `DuplicateTable`/`type already exists`, or the app errors with `column X does not exist` after a deploy.

1. **Stop and take a backup** (`pg_dump -Fc`).
2. `alembic current` and `alembic heads`. Compare with the tables and columns that really exist in the database.
3. **Never run `alembic stamp <head>` to make an error go away.** It only rewrites the label, so the app then believes columns exist that do not. This caused the production outage where `teachers.phone_verified` was missing after a stamp to 0019.
4. If the label is wrong: stamp back to the revision whose schema the database actually matches, then `alembic upgrade head`.
5. If an upgrade fails because an object already exists, work out which one, then either make that migration conditional or, once you have confirmed the schema equals that revision, stamp **only that one revision** and continue.
6. Verify: `alembic current` equals `alembic heads`, then sign up and log in as a test account.

### Users say they are locked out
1. Find the account in `/admin` and read its state and reason.
2. `banned (payment)`: it lapsed. Either they pay, or a founder uses **Extend grace** (only ever later) after the founders agree.
3. `banned (admin)`: a founder banned it; check the audit log for who and why before lifting.
4. Many accounts at once and not intended: someone set `ENFORCEMENT_START`. Blank it and restart; lockouts vanish because access is computed ([business-rules.md](business-rules.md#3-access-lifecycle)).
5. A student/parent sees "contact your institute": the institute owner's plan lapsed; they cannot pay it.

### Ban or unban an account (founders)
`/admin` > account > **Ban** (reason required) or **Lift ban**. Both are written to the audit log. A payment lapse is not lifted here: payment or extending grace does that.

### Payment captured but fee still shows unpaid
1. Razorpay dashboard: is the payment `captured`? If not, nothing to do.
2. Webhook deliveries: was `payment.captured` delivered and what status did we return? `400` = signature mismatch (wrong `RAZORPAY_WEBHOOK_SECRET`), `503` = secret blank, `5xx` = our bug (Razorpay retries).
3. Fix the cause, then **redeliver** the webhook from the dashboard. Capture is idempotent, so redelivery cannot double count.
4. If it never arrives, ask the student to open the fee page: `/payments/verify` also records it.

### Subscription charged but plan not upgraded
Same checks with `subscription.charged` / `payment.captured` for the "upgrade now" Order. Redeliver; the services are idempotent. Confirm the invoice exists in the account's invoices list.

### Fee reminders did not go out (or went out twice)
- The job runs **once a day at `FEE_REMINDER_HOUR` in UTC** (9 means 14:30 IST) inside the API process, so it only runs while that instance is up at that time.
- Not sent: `FEE_REMINDER_ENABLED=false`? Owner's plan lacks `fee_reminders`? WhatsApp template not approved (falls back to SMS)?
- Sent twice: more than one API instance is running. Set `FEE_REMINDER_ENABLED=false` on all but one.

### A person cannot log in (locked out by wrong tries)
Every login counts wrong tries **per phone**: 5 in 15 minutes locks that phone for 15 minutes, doubling on repeats up to 24 hours, and the 429 message says how to recover.
- **Parent or student:** the teacher (or institute admin) resets the PIN/password; that clears the lock at once.
- **Teacher or institute owner:** Forgot password (needs a code on their phone) lifts it. If the phone is past the OTP caps they cannot get a code; wait for the hour to roll over.
- **Founder:** `python -m scripts.create_platform_admin <phone> "<password>"` resets the password and clears the lock; or wait it out.
- Many people locked at once from one place: check `RATE_LIMIT_TRUST_FORWARDED_FOR` (below).

### Everyone gets 429 on login or signup in production
The API sits behind a proxy and sees the proxy's IP for every user, so all users share one per-IP bucket. Set `RATE_LIMIT_TRUST_FORWARDED_FOR=true` **only** if exactly one trusted proxy is in front, then restart.

### Signup or password-reset codes do not arrive
1. Is the number a 10-digit Indian mobile? Others are refused with a 400 (`OTP_INDIAN_NUMBERS_ONLY`).
2. Cooldown (60 s), 5 per phone per hour, or the **1000 per day total** ceiling (the API logs a warning when the daily one is hit; a sustained attack can block real users until it eases).
3. WhatsApp templates `signup_verification_otp` / `password_reset_otp` approved? If not, SMS is the fallback: check Twilio credentials and the `+91` handling (never tested live).
4. Password reset deliberately answers the same way for every case, so the user only sees "wait a minute"; look in `notification_logs`.

### An institute teacher sees no students, classes or tests
Almost always: no batches assigned. The institute admin assigns them (institute dashboard, teacher list, **Assign batches**). After migration 0022 every former owner-teacher is in this state until assigned. Institute teachers also cannot see fees or billing by design.

### A test paper or photo will not open (403)
The signed link expired (default one hour) or was altered. The client asks again (`POST /tests/{id}/start` resumes the attempt with a fresh link). If it fails for everyone with S3: bucket must be private and reachable with the configured key; endpoint/region correct; try one presigned URL by hand.

### Browser shows a CORS error
`CORS_ORIGINS` must list the site's exact origin (scheme and host, no trailing slash). Changing it needs a restart.

### Turn phone messages on or off for an account (founders)
`/admin` > Directory > the institute or freelancer row > **Phone alerts** On/Off (with a confirm). Default is off. Off means *important* announcements and teacher-to-parent messages still go in-app but nothing is sent to phones. **There is no quota**: while it is on, that account's sends are unlimited and paid by Wandor. The change is not written to the audit log, so note it somewhere.

### The bell is slow to update or the table is large
The bell polls every 60 s while the tab is visible; there is no push. `notifications` rows are never pruned (about two per student per class change); schedule a periodic delete of rows older than about 90 days when volume matters.

### Onboard a paying institute's payouts
`python -m scripts.set_payout_account --institute-phone <phone> --account-id acc_XXXX` after KYC in Razorpay Route. `--clear` removes it. Operator-only on purpose, because it decides where fee money goes.

### Reset an institute owner's password
`python -m scripts.set_institute_password --phone <phone> --password "<new>"`.

### Create a founder login
`python -m scripts.create_platform_admin <phone> "<password>"`.

## 4. Scheduled work

One in-process job: the daily fee reminder (`services/fee_reminders.py`). Nothing else is scheduled; access lifecycle is computed on demand. The run returns `{checked, sent, failed, skipped_plan}` but does not log it yet, so you cannot see from logs whether it ran; adding a log line is a small, worthwhile change. If you move to several instances, run the job on exactly one.

## 5. Incident response

1. **Declare**: one person leads, others help. Write times as you go.
2. **Contain**: roll back, disable a feature, rotate leaked secrets.
3. **Communicate**: tell the co-founders at once; tell affected users plainly if data or money was involved.
4. **Fix** and **verify** with the smoke test ([deployment.md](deployment.md#8-release-procedure)).
5. **Postmortem** within 3 working days, blameless, using the template below; store it in `docs/postmortems/`.

### Postmortem template
```
# <date> <short title>
Severity / duration / who was affected
Timeline (UTC, with IST in brackets)
Root cause
What went well / what went badly
Action items (owner, due date)
```

## 6. Dependency failures

| If this is down | Effect | What to do |
|---|---|---|
| Supabase | Whole app down | Wait for status; if long, restore to a new database |
| Razorpay | No new payments; existing access unaffected; webhooks retry later | Nothing; redeliver missed webhooks after recovery |
| WhatsApp | Messages fall back to SMS; the in-app bell is unaffected | Check Meta status and template approvals |
| Twilio | No SMS fallback | Failed messages are logged and not retried |
| Object storage | Test papers and photos unavailable (links fail) | Provider status; nothing else is affected |

## 7. Capacity

One instance comfortably serves a few hundred accounts (never load-tested). The first things to hurt: the admin account list/stats (loads all subscriptions in Python), sequential notification sends for large batches, the unindexed tenant columns on big tables ([database.md](database.md#4-indexing)), the growing `notifications` table, and the in-memory rate limiter once you add instances. See the limits table in [architecture.md](architecture.md#8-known-architectural-limits).
