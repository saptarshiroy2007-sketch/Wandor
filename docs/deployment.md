# Deployment guide

**Audience:** whoever ships Wandor to production. **Owner:** lead developer (with the co-founder who owns Razorpay and hosting accounts).
There is **no CI/CD pipeline and no Dockerfile in the repo yet**; this page documents the manual process that works today and what to automate next. Where the hosting provider matters it says so; the API host is not fixed by the code.

## 1. Deployment architecture

```mermaid
flowchart LR
    subgraph Users
      B[Browser]
      P[Android phone<br/>later]
    end
    B --> WEB["Static host<br/>webapp/dist (vercel.json: all paths -> index.html)"]
    B -- HTTPS --> API
    P -- HTTPS --> API["API host<br/>uvicorn app.main:app (ONE instance)"]
    API --> DB[("Supabase Postgres<br/>Session pooler")]
    API --> S3[("PRIVATE S3-compatible bucket<br/>test papers, photos")]
    API --> EXT["Razorpay / WhatsApp / Twilio"]
    EXT -- webhook --> API
```

| Part | Production | Notes |
|---|---|---|
| Database | Supabase Postgres | Use the **Session pooler** connection string (`...pooler.supabase.com:5432`); the app uses SQLAlchemy connection pooling itself |
| API | Any host that runs a Python process with a public HTTPS URL | Run **one instance, one worker** (the rate limiter and the daily reminder job are in-process) |
| Web app | Any static host (config exists for Vercel) | Needs `VITE_API_BASE_URL` at build time; **without it the built site calls `http://localhost:8000`** |
| Android | **Not generated yet** | See section 6 |
| Files | `STORAGE_BACKEND=s3` with a **private** bucket | Local disk is lost on redeploy. Files are only handed out as expiring signed links |

## 2. Environments

| | Local | Staging (recommended) | Production |
|---|---|---|---|
| Database | SQLite or local Postgres | A **separate** Supabase project | Production Supabase project |
| Razorpay | none / test keys | **Test mode** keys, test plans, test webhook | Live keys, live plans, live webhook |
| Messaging | off | off, or a test number | WhatsApp templates approved, Twilio live |
| `ENFORCEMENT_START` | blank | set in the past to rehearse grace and ban | blank until release day |
| Purpose | development | rehearse every release and every migration | customers |

Never point staging at production data or production Razorpay keys.

## 3. Secrets management

- Never commit secrets. Keep `.env`, S3 keys and Razorpay keys out of the repo and out of any zip you share. (The project zip you send around should not contain `backend/.env` either.)
- Production secrets live in the API host's secret/environment store.
- Which settings are secret: [reference/configuration.md](reference/configuration.md) (marked **Secret**). Anything starting `VITE_` is public by design.
- Rotate on suspicion of leak, when a team member leaves, and at least yearly. `JWT_SECRET` rotation logs everyone out; Razorpay key/webhook secrets must change in the dashboard and the host together.
- Owner of each secret: Razorpay and hosting accounts, the co-founder; Supabase, Meta, Twilio and the storage bucket: whoever created them. Record who in a private password manager, not in the repo.

## 4. Backend deployment (manual, any host)

**Build:** `pip install -r backend/requirements.txt` (tested on Python 3.13; use 3.12 or newer).
**Release step (before new code takes traffic):** `cd backend && alembic upgrade head`.
**Start:** `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1` (the app reads `backend/.env` from its working directory, so start it from `backend/`).
**Server settings that must be set for a real launch** (see [reference/configuration.md](reference/configuration.md)): `JWT_SECRET` (long, random, never the example), `DATABASE_URL`, `CORS_ORIGINS` (your real site origins, not `*`), `RATE_LIMIT_TRUST_FORWARDED_FOR=true` **only if exactly one proxy** (Render, nginx) sits in front, and the storage block below. The API logs a warning at startup if storage is local on a real database or if no platform commission is set.
**Health check:** `GET /health` returns `{"status":"alive"}`.

### Containerization (not in the repo; starting point, untested)

```dockerfile
FROM python:3.12-slim
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ .
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
```

Running migrations at container start is fine for a single instance; with more than one instance run them as a separate release job.

## 5. Web app deployment

```
cd webapp
echo VITE_API_BASE_URL=https://your-api.example.com > .env.production   # no trailing slash; set it on the host (Vercel env) too
npm ci
npm run build          # outputs webapp/dist
```

Upload `dist/` to the static host. Client-side routing needs every path to serve `index.html` (`vercel.json` already does this; other hosts need the equivalent rewrite). The API must allow the web origin (CORS is `*` today; tighten before launch).

## 6. Android app

**Status: not built.** The repo has `webapp/capacitor.config.ts` (app id `com.wandor.app`, web dir `dist`), the Capacitor packages in `package.json`, and the lock plugin source in `webapp/android-plugin-src/` (Kotlin). The `webapp/android/` project does not exist, so no APK can be built and the locked-test lock is a no-op everywhere. Also still to do: a launcher icon and splash, the status bar and back-button handling, and an HTTPS API URL baked into the build.

When you are ready:
1. Deploy the API first and have its HTTPS URL.
2. `cd webapp && npm ci && VITE_API_BASE_URL=https://your-api.example.com npm run build && npx cap add android && npx cap sync android`.
3. Copy `android-plugin-src/` into `android/app/src/main/java/com/wandor/app/plugins/`, register `LockTaskPlugin` in `MainActivity` before `super.onCreate`, and forward `onUserLeaveHint` to it. (The plugin is Kotlin; the generated project is Java-only, so either add Kotlin support or port it to Java.)
4. Open `webapp/android/` in Android Studio, let Gradle sync, **Build > Build APK(s)** for a test build.
5. Add `webapp/android/` to the repo (it holds your plugin and manifest edits; the current `.gitignore` excludes it, so change that) while ignoring `android/app/build`, `.gradle` and `local.properties`.
6. Test on a real phone with the checklist in [testing.md](testing.md#6-manual-android-checklist-once-the-app-exists).
7. **Play Store release:** create a signing key (**Build > Generate Signed Bundle / APK**), back up the keystore and passwords (lose them and you can never update the app), build an `.aab`, upload to Play Console, bump `versionCode`/`versionName` each release. Google Play, Razorpay and Meta also want a **privacy policy and terms** link, and none exists in the app yet.

**Push notifications are not part of this project.** The bell is in-app and polls. If push is wanted later, FCM is the Android route ([ADR-0012](adr/0012-fcm-for-push.md)); the free Spark plan costs nothing, but the code is not here.

## 7. Third-party setup (once)

| Service | What to configure |
|---|---|
| Razorpay | Create four Plans (Basic/Pro, monthly/yearly) priced at **base + GST** as `GET /billing/plans` reports; put their `plan_xxx` ids in the four `RAZORPAY_PLAN_*` settings. Add the webhook `https://<api>/payments/webhook` with the events in [api.md](api.md#6-webhooks-and-integrations) and set `RAZORPAY_WEBHOOK_SECRET` to its secret. For student-fee payouts, KYC a Route linked account per institute/teacher, then `python -m scripts.set_payout_account`. Set `FEE_PLATFORM_COMMISSION_BPS` before enabling online fees (otherwise Razorpay's fee comes out of your account). Set the `SELLER_*` invoice details |
| WhatsApp (Meta) | Create and get **approved** these templates (approval can take days, so start early). The code sends them with **no variables** except where noted, and falls back to SMS, which carries the full text: `signup_verification_otp`, `password_reset_otp`, `class_scheduled`, `class_cancelled`, `class_rescheduled`, `attendance_absent`, `test_result`, `fee_created`, `payment_receipt`, `fee_reminder` (or a 4-variable `fee_reminder_v2` with `FEE_REMINDER_TEMPLATE` and `FEE_REMINDER_TEMPLATE_VARS=true`), `class_cancelled_staff`, `parent_request_staff`, `parent_reply`, `admin_reply_staff`, `admin_announcement_staff`, `important_notice`, `teacher_message`. Set `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_ACCESS_TOKEN`. Then send one real message to an Indian number: the `+91` handling (`DEFAULT_COUNTRY_CODE`) has never been tested live |
| Twilio | SID, token, from-number for the SMS fallback |
| Object storage | Create a **private** bucket (Supabase Storage, Cloudflare R2, Backblaze B2 or S3; never public, no public-read ACL). Set `STORAGE_BACKEND=s3`, `S3_BUCKET`, `S3_ENDPOINT_URL` (Supabase: `https://<project-ref>.storage.supabase.co/storage/v1/s3`; blank for AWS), `S3_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`. `S3_PUBLIC_BASE_URL` is ignored. Then upload a test paper and open it as a student to confirm the expiring link works. Without this, uploads sit on the server's disk and vanish on redeploy |
| Phone alerts | Off for every account by default. A founder turns them on per institute or freelancer in `/admin`. There is **no quota or billing** for phone messages yet, so each switched-on account is an uncapped cost |

## 8. Release procedure

**Before:** tests pass; `python -m scripts.gen_docs --check` clean; `npx tsc --noEmit` and `npm run build` clean; migration reviewed; CHANGELOG updated; **backup taken** (`pg_dump ... -Fc`); rehearsed on staging.

1. Announce a short window if the change is risky.
2. Take the backup.
3. Run `alembic upgrade head` against production (from a machine with the production `DATABASE_URL`); confirm `alembic current` shows the new head.
4. Deploy the API; check `/health`, log in, load a dashboard.
5. Deploy the web build.
6. For a mobile change: ship the new app; remember old installs keep calling the new API, so the API must stay backward compatible ([api.md](api.md#1-basics)).
7. Smoke test: log in as each role, open `/admin`, send a test class notice.
8. Tag the release and add it to [CHANGELOG.md](../CHANGELOG.md).

### First production release checklist

**Migrations 0020 to 0025 have never run on Supabase**, and everything so far has been tested only on SQLite. Do this on a staging database first, then production:

1. Take a backup. Run `alembic current`; it must be the revision the database really matches (never `stamp` to fix an error, see [operations.md](operations.md#recovering-from-a-failed-or-mislabelled-migration)).
2. **Before 0022**, tell existing institutes: former owner-teachers lose all batches until the institute admin assigns them again (0022 drops `teachers.is_owner`; nothing is deleted).
3. `alembic upgrade head` (head is 0025; 0019 also backfills a free subscription row for every account that had none).
4. Exercise the whole app once on Postgres: sign up and log in as every role, create a batch, mark attendance, create and take a test, record and pay a fee. Run the upgrade and payment code with two simultaneous requests (row locking differs from SQLite).
5. Create both founder logins: `python -m scripts.create_platform_admin <phone> "<password>"`.
6. Check `/admin`: the account list and both directories show every account.
7. **Only then** set `ENFORCEMENT_START`, to a date that gives customers real notice (announce it first; do not copy the README's example). From that moment every unpaid or free-tier account starts its clock: limited features after 3 days, banned after 18 days in total. Blank = lifecycle off, which is the state today: nobody is ever locked for non-payment.

## 9. Rollback

| What went wrong | Rollback |
|---|---|
| Bad API code, schema unchanged or additive | Redeploy the previous tag. Additive migrations (new nullable column/table) are safe to leave in place |
| Bad migration | `alembic downgrade -1` **only if** the migration's downgrade has been tested and no new data would be lost; otherwise restore the pre-migration backup into a new database and switch `DATABASE_URL` |
| Bad web build | Redeploy the previous `dist` |
| Bad Android build (once it exists) | Users keep the old app until they update; ship a fixed build. A Play release can be halted/rolled back in Play Console |
| Locked the wrong accounts (lifecycle) | Blank `ENFORCEMENT_START` and restart: the whole lifecycle switches off instantly (access is computed, not stored). Admin-bans are separate; lift them in `/admin` |

## 10. Disaster recovery

Targets to agree with the co-founders (suggested): lose at most 24 hours of data (daily backup), be back within 4 hours. Steps: provision a new Postgres, restore the latest dump (`pg_restore`), set `DATABASE_URL`, run `alembic current` and `alembic upgrade head`, redeploy the API, point Razorpay's webhook at the live URL, re-upload or re-point object storage, confirm with the smoke test. Rehearse once on staging. What a database backup does not contain: uploaded files (they live in the bucket), Razorpay's records.

## 11. To automate next

A CI workflow ([testing.md](testing.md#10-suggested-ci-not-set-up-yet)); a Dockerfile in the repo; `alembic upgrade head` as a release job; a staging environment; an uptime monitor on `/health` and error monitoring such as Sentry ([operations.md](operations.md)); a daily database backup with one restore rehearsed.
