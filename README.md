# Wandor

Coaching management for Indian teachers and institutes: schedule classes, take attendance, run tests
(MCQ, and locked document tests once the Android app exists), message parents and students, and collect student
fees. Teachers and institutes subscribe to Wandor; the two founders run the business from a separate admin panel.

**Stack:** FastAPI + SQLAlchemy 2 + Alembic on Postgres (Supabase), React 18 + Vite, Capacitor 6 (Android wrapper,
not generated yet), Razorpay for payments, WhatsApp/Twilio for phone messages, an in-app notification bell.

**Roles:** Super admin (the founders), Institute admin, Institute teacher (assigned batches only, no money),
Freelance teacher, Student, Parent. See [docs/business-rules.md](docs/business-rules.md).

## Documentation

All docs live in **[docs/](docs/README.md)**. The usual starting points:

| I want to... | Read |
|---|---|
| Run it locally | [docs/development.md](docs/development.md) |
| Understand the design | [docs/architecture.md](docs/architecture.md), [docs/adr/](docs/adr/README.md) |
| Know the rules (roles, plans, grace, ban, messaging) | [docs/business-rules.md](docs/business-rules.md) |
| See tables / endpoints / env vars | [docs/reference/](docs/reference) (generated from code, never edit by hand) |
| Deploy or fix production | [docs/deployment.md](docs/deployment.md), [docs/operations.md](docs/operations.md) |
| Run the tests | [docs/testing.md](docs/testing.md) |
| See what is left before launch | [docs/deployment.md](docs/deployment.md#first-production-release-checklist) and the open lists in HANDOFF.md |

History: [CHANGELOG.md](CHANGELOG.md) and HANDOFF.md (the running engineering log; START_HERE.md is the short brief for a new AI session).

## Repository layout

```
backend/    FastAPI app (app/), Alembic migrations (alembic/, 0001 to 0025), tests (tests/), operator scripts (scripts/)
webapp/     React app; android-plugin-src/ holds the lock plugin source (no android/ project yet)
scripts/e2e real-browser seed + check scripts (manual)
docs/       documentation; docs/reference/ is generated
```

## Quick start

```bash
# backend
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # set JWT_SECRET at least
alembic upgrade head            # on Postgres, never rely on create_all
uvicorn app.main:app --reload

# web app (second terminal)
cd webapp && npm ci && npm run dev      # http://localhost:5173

# checks
cd backend && python -m pytest tests -q && python -m scripts.gen_docs --check
cd webapp && npx tsc --noEmit && npm run build
```

Full setup and troubleshooting: [docs/development.md](docs/development.md). Without WhatsApp, Twilio or Razorpay
keys the app still runs; messages fail quietly and online payment is off.

## Where things stand

Built: auth and lockouts for every role, classes and a week grid for institute admins, attendance (with late),
tests (MCQ and locked document), fees (Razorpay Route, ledger, part payments), subscriptions with GST invoices and
prorated upgrades, parent and student messaging, the in-app notification centre, private uploads with signed
links, the platform admin with the paid, buffer, grace, ban lifecycle, and the redesigned web UI.

**Not verified:** everything on Postgres (migrations 0020 to 0025 have only run on SQLite), real Razorpay, WhatsApp,
SMS and S3 delivery, a real phone and a screen reader.

**Not built:** the Android project (only the plugin source), push notifications, phone-message quota and extras
billing, a privacy policy and terms page, error monitoring, CI.

## Android app

Not generated yet. Steps and the Play Store notes are in [docs/deployment.md](docs/deployment.md#6-android-app).

## Billing and fee payments

Subscriptions (what institutes/teachers pay Wandor), online fee payment by students and parents
(Razorpay Route), part-payments, receipts, refund handling and fee notices are built. Status, setup
steps, open decisions and the remaining phases are in **HANDOFF.md -> "WHAT TO DO NEXT (billing)"**.
Backend tests (run from `backend/`): `python -m pytest tests -q` (see [docs/testing.md](docs/testing.md)).

Subscription prices in `backend/app/plans.py` are **base prices excluding GST**; GST (`GST_RATE_BPS`, 18% default) is added on top. Create each Razorpay Plan at base + GST - `GET /billing/plans` returns the exact paise to use.

Every successful subscription charge (Razorpay `subscription.charged` webhook) becomes a numbered tax invoice (`WND/2627/000001`); the account's billing manager lists them with `GET /billing/invoices` and opens one with `GET /billing/invoices/{id}`.

**Upgrade now (prorated).** An active paid subscription can move to a higher plan immediately and pay only for the rest of the current period: `POST /billing/upgrade/quote` (read-only price), `POST /billing/upgrade` (creates a one-off Razorpay Order), Checkout in the browser, then `POST /billing/upgrade/verify` (the payment webhook applies it too). Proration runs on the base price, GST is added on top, and the charge becomes a `kind="proration"` invoice. It uses an Order rather than Razorpay's subscription-update API, so it also works for UPI Autopay subscriptions. Only upgrades on the same billing cycle; downgrades and cycle changes stay on `POST /billing/change-plan` (effective at renewal). Rules and failure modes: `backend/app/services/upgrades.py` and HANDOFF.md, Phase 4.3.

**Billing UI (4.4).** The Billing page shows prices as base + GST, an "Upgrade now" panel (quote -> Checkout -> verify), a "subscribe again" card when an upgrade needs re-authorising, and an Invoices list with a printable page at `/billing/invoice/:id`. Set `SELLER_LEGAL_NAME`, `SELLER_GSTIN` and `SELLER_ADDRESS` in `backend/.env` so invoices carry the seller details.

**This copy ships without Razorpay credentials.** Online payment features are off until you add
`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` (and plan ids) to `backend/.env`. Everything
else, including recording cash/UPI payments by hand, works without them. See HANDOFF.md.

## Platform admin

A founder-only panel at **`/admin-login`** (not linked from anywhere in the app) shows paying/total/gained numbers, revenue, and every account with controls to extend grace, ban and lift a ban. It also drives the account lifecycle: paid/trial period ends -> 3-day buffer -> 15 days of limited grace (no attendance marking, test creation, new test attempts or analytics) -> ban. A payment restores access; a manual ban is separate and is not lifted by payment. Details: HANDOFF.md, "platform admin + account lifecycle".

**Release checklist** (in this order; the founder script needs the tables from migration 0019)
1. Deploy the backend and webapp.
2. `cd backend && alembic upgrade head` (migration 0019 creates `platform_admins`, so this must come before step 3; **0020 to 0025 have never run on Supabase**, so back up first and read [docs/deployment.md](docs/deployment.md#first-production-release-checklist)).
3. Create both founder logins: `cd backend && python -m scripts.create_platform_admin <phone> <password>` (run once per founder; re-running updates the password).
4. Set `ENFORCEMENT_START` in `backend/.env` to the date you have chosen and announced to customers (UTC, ISO format) and restart. Do not copy an example date. Until it is set, nothing changes for any account.

**What happens at that date:** accounts already unpaid or on the free tier get a 3-day buffer from `ENFORCEMENT_START`, then 15 days of limited grace, and are banned 18 days after the release date unless they pay (or a founder extends their grace).

With `TRIAL_DAYS=0` a brand-new account has no trial (it gets a free/active row) and, once enforcement is on and `ENFORCEMENT_START` + 18 days has passed, is banned until it subscribes.
