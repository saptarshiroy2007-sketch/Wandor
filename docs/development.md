# Developer guide

**Audience:** a developer setting up, changing and shipping Wandor. **Owner:** lead developer.

## 1. Repository layout

```
wandor/
  README.md            project overview (start here)
  HANDOFF.md           running engineering log: decisions, bugs found, what is open
  CHANGELOG.md         what changed per release
  dev.ps1 / dev.sh     start backend + web app together
  backend/
    app/               the API (routers, services, models, schemas)   -> code-guide.md
    alembic/           migrations (0001..0025)
    scripts/           operator CLIs + gen_docs.py
    tests/             pytest suite (SQLite by default, Postgres optional)
    requirements.txt   runtime deps          requirements-dev.txt   + pytest
    .env.example       every setting with comments (copy to .env)
  webapp/
    src/               React app                                       -> code-guide.md
    android-plugin-src native plugin source (Kotlin). The Android project itself is NOT generated yet
  scripts/e2e/         seed + real-browser check scripts (manual, see testing.md)
  docs/                you are here
  *-preview.html, ui-*-screenshot.png   reference files from earlier UI sessions; not part of the app
```

## 2. Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | **3.11 to 3.13** | 3.14 is too new: pinned packages (pydantic-core) have no wheel and fall back to compiling Rust/C |
| Node.js | 18+ (20 LTS fine) | for the web app |
| Postgres | optional | dev can use SQLite; use Postgres to match production |
| Android Studio | latest stable | only once you generate the Android app (it bundles the SDK and a JDK 17) |
| Playwright + Chromium | optional | only for `scripts/e2e/` browser checks |

## 3. First-time setup

**Windows (PowerShell), from the project root**

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env            # then edit: DATABASE_URL and JWT_SECRET are the two required values
cd ..\webapp
npm install
```

**macOS / Linux**

```bash
cd backend && python3 -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt && cp .env.example .env
cd ../webapp && npm install
```

Minimal `backend/.env` for local development (SQLite, no external services):

```
DATABASE_URL=sqlite:///./wandor.db
JWT_SECRET=any-long-random-string
```

With SQLite the tables are created automatically on first start. With Postgres run `alembic upgrade head` instead.

`webapp/.env` (optional): `VITE_API_BASE_URL=http://localhost:8000`.

## 4. Running it

```powershell
# terminal 1 (backend/, venv active)
uvicorn app.main:app --reload            # http://localhost:8000  (docs at /docs)
# terminal 2 (webapp/)
npm run dev                              # http://localhost:5173
```

Run backend commands from `backend/`: `.env` is read from the current directory, so starting uvicorn or alembic elsewhere silently uses the wrong (or no) settings. `dev.ps1` / `dev.sh` at the project root start both servers. Without WhatsApp/Twilio/Razorpay keys the app still runs: notifications fail quietly and online payment is unavailable.

Create a founder login to see the admin panel at `/admin-login`:
`python -m scripts.create_platform_admin <10-digit-phone> "<password>"` (from `backend/`).

## 5. Environment configuration

All settings, defaults and which are secret: [reference/configuration.md](reference/configuration.md). Rules: `.env` is never committed; production values live in the host's secret store; `VITE_*` values are public.

## 6. Everyday commands

| Task | Command (from `backend/` unless noted) |
|---|---|
| Run tests | `python -m pytest tests -q` (about 6 to 8 minutes; run it in the background and tail a log) |
| Tests against Postgres | `TEST_DATABASE_URL=postgresql+psycopg://... python -m pytest tests -q` |
| New migration | edit `app/models.py`, `alembic revision -m "describe it"`, write it by hand, `alembic upgrade head`, `alembic downgrade -1`, `alembic upgrade head` |
| Check models vs DB | `alembic check` |
| Regenerate reference docs | `python -m scripts.gen_docs` (and `--check` before release) |
| Type-check web | `npx tsc --noEmit` (from `webapp/`) |
| Build web | `npm run build` |
| Browser check of a feature | see `scripts/e2e/README.md` (seed a SQLite DB, start the API and `vite preview`, run a check script) |

## 7. Coding standards

- **Python:** type hints on public functions; Pydantic models for every request/response; `HTTPException(detail="plain sentence")` for errors; no business logic in routers (put it in a service); never write a raw tenant filter (use `scoping.py`); never mutate a fee's paid state outside `fee_ledger`; never read `Subscription.plan` to gate a feature (use `effective_plan`/`has_feature`); money as integer paise; times as naive UTC.
- **TypeScript/React:** function components and hooks; API calls only through `api/client.ts`; no secrets in the bundle; user-facing text is plain, sentence case, says what happens ("Save changes", not "Submit").
- **Comments:** explain *why* and the rule being protected. A module docstring states the invariants.
- **Tests:** every change gets tests written first; every bug fix gets a test that fails without it.
- **UI states:** a list that fails to load shows `ErrorState` (from `components/ListState.tsx`), never "No X yet"; use `errText()` for error text, never put a raw `detail` (which can be an array) into state; money is parsed and compared in integer paise (`lib/money.ts`); show a dash or empty state, never an invented number.
- **Handoff:** the repo's standing rule is to append a section to `HANDOFF.md` for every change (what was asked, what changed, how it was verified, what was *not* verified).

## 8. Git workflow (recommended; the project is not under git yet)

1. `git init`, commit the current tree, add a remote. The repo's `.gitignore` already excludes `.env`, `venv/`, `node_modules/`, `dist/`, `uploads/` and `*.db`. Check it also covers keystores (`*.jks`, `*.keystore`) and `google-services.json` before the Android project is generated, and that the stray `backend/uploads/*.pdf`, the `ui-*` screenshots and `*-preview.html` files are moved out of the root first.
2. `main` is always deployable. Work on short branches (`fix/...`, `feat/...`); one concern per branch.
3. Pull request checklist: tests added/updated and passing; `python -m scripts.gen_docs --check` clean; migration reviewed (empty-Postgres safe, downgrade works); no secrets; docs touched if behaviour changed; [CHANGELOG.md](../CHANGELOG.md) line added.
4. Squash-merge with a message that says *why*.
5. Tag releases `vYYYY.MM.DD` (or semver); the tag is what you roll back to.

## 9. Debugging

| Symptom | Look at |
|---|---|
| 500 on every login with "column ... does not exist" | The database schema is behind the code. `alembic current` vs `alembic heads`; run `alembic upgrade head`. Do not `stamp` ([database.md](database.md#3-migrations)) |
| `FATAL: (ENOTFOUND) tenant/user ... not found` | Wrong/stale Supabase `DATABASE_URL`, or the project is paused. Copy the **Session pooler** string again |
| Alembic `DuplicateTable` / `type ... already exists` | Schema drift ([operations.md](operations.md#recovering-from-a-failed-or-mislabelled-migration)) |
| 404 on an id that exists | Tenant scope: you are logged in as a different tenant. Cross-tenant ids are 404 on purpose |
| 403 with `X-Account-Status` | The account is banned (payment or admin). `ENFORCEMENT_START` set? Check `/admin` |
| 402 on attendance/tests | The account is in grace; payment restores it |
| Webhook "Invalid signature" | `RAZORPAY_WEBHOOK_SECRET` differs from the dashboard secret |
| 429 while testing | The rate limiter; set `RATE_LIMIT_ENABLED=false` locally |
| Browser says CORS error | `CORS_ORIGINS` does not list the site's exact origin (scheme + host, no trailing slash) |
| Everyone hits 429 on login in production | The API is behind a proxy and `RATE_LIMIT_TRUST_FORWARDED_FOR` is still `false`, so all users share one IP bucket |
| "We can only send codes to Indian mobile numbers" | `OTP_INDIAN_NUMBERS_ONLY=true` (default); use a 10-digit number starting 6 to 9 |
| Locked after wrong PIN/password | Per-phone lockout: wait it out, or reset the secret from the teacher/admin screen, or complete Forgot password ([security.md](security.md)) |
| Uploaded file link gives 403 | The signed link expired (default 1 hour) or was edited; ask the API for a fresh one |
| WhatsApp/SMS never arrive | Bare 10-digit phones need `DEFAULT_COUNTRY_CODE`; check credentials and that templates are approved (not yet tested live) |
| Times off by 5:30 | Something stored local time. Everything stored must be UTC ([ADR-0002](adr/0002-utc-timestamps.md)) |

Logs: uvicorn prints to the console; notification and payment failures are logged and swallowed, so search the log for `failed`. Interactive API explorer: `/docs`.

## 10. Onboarding a new developer (one hour)

1. Setup (section 3) and run the tests (in the background).
2. Read [architecture.md](architecture.md), then [code-guide.md](code-guide.md) section 1.
3. Create a freelance teacher, an institute with one assigned teacher, a student and a founder locally; schedule and cancel a class; mark attendance; watch the student's bell.
4. Skim [business-rules.md](business-rules.md); read the three invariants at the top of `services/subscriptions.py` and the repo rules in the next section.
5. Fix a small bug with a test, via the PR checklist above.
