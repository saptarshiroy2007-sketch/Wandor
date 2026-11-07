# START HERE (read this first, it is short)

**Project:** Wandor - SaaS for Indian coaching centres. FastAPI + SQLAlchemy + Alembic backend (`backend/`), React + TypeScript + Vite webapp (`webapp/`), Capacitor wrapper. The owner is a student founder who writes tersely; be direct, give concrete opinions, avoid long generic advice.

## CURRENT TASK (2026-11-06): the gap audit is COMPLETE; ask the owner what is next
The roles plan, the money/billing work and the whole gap audit (A1..C12) are finished (migration head 0025; uploads, PIN lockout, OTP caps and the UI/UX cleanup (roster badge, retry state, code-splitting, F7, F10) done; then the silent-list retry states, phone country code, honest OTP screens, expiring paper link and teacher/institute lockout, see HANDOFF's last three sections). Nothing from the audit is open. Real next candidates, from HANDOFF's last section: run migrations 0020-0024 on Supabase, build the WhatsApp quota / Rs 0.40 extras billing, Phase 5 billing go-live, the upgrade findings. Ask the owner which one; do not start unasked.
1. Open `HANDOFF.md` and read the section **"Gap audit: the open list (source of truth)"** near the END of the file, then the LAST section after it (the list marks DONE items; everything is done; HANDOFF's LAST section is the source of truth): it lists every open item with its exact scope, the owner's decisions, and the agreed order. Then read the last sections above it ("gap audit step 2", "gap audit B4") to see the house style of a finished item.
2. Work ONE item per turn, in the listed order. The owner starts each item by saying "go" (terse, often lower-case); do not ask what to do next, take the next item. Ask only when a decision is really the owner's (money, who may do what).
3. Every item ends the same way: tests written first (and shown failing), mutation-check the scope/permission guards, full backend suite green, `tsc --noEmit` + `vite build`, a real-browser check (see `scripts/e2e/README.md`), then a new section appended to HANDOFF.md (what changed, verified, NOT verified, known limits, updated audit status) and a new zip `Wandor-updated_<N+1>.zip` (files at the archive root, no node_modules/dist/__pycache__/.git) with the screenshots as `ui-<topic>-screenshot.png`.
4. Reply to the owner short: what you built, how you checked it, anything that needs his decision. No long walkthroughs.

## Docs
Full documentation is in `docs/` (start at `docs/README.md`). `docs/reference/*` is generated: after changing a model, endpoint or setting run `cd backend && python -m scripts.gen_docs` (and `--check` to verify). Update the hand-written page that the change touches, add a line to `CHANGELOG.md`, then the HANDOFF section.

## Roles (names are final)
Super admin = the two founders (`/admin`). Institute admin = coaching-centre owner. Institute teacher = employed by an institute, assigned batches only, NO money. Freelance teacher = independent, everything for own students, fully separate from institutes.

## Hard rules of this repo
- Fee paid/unpaid state changes ONLY through `services/fee_ledger.py`.
- Every change needs tests. Full suite: `cd backend && python -m pytest tests -q` (317 passed at last run, ~6 min: run it in the background and tail a log).
- UI changes: also deliver a standalone `ui-<topic>-preview.html` outside the zip (see HANDOFF "Standing rule for UI changes").
- Never fake data in the UI: show a dash or an empty state, never an invented number.
- Be honest in HANDOFF about what was NOT verified (Postgres, real device, Razorpay live are all still unverified).

## Environment tips (learned the hard way)
- Install deps in the FOREGROUND with a timeout: `pip install -r backend/requirements.txt pytest --break-system-packages`, `cd webapp && npm ci`. Background installs silently died.
- Background servers: start with `setsid nohup ... &`, and stop them by PID. Do NOT use `pkill -f` (it matches and kills your own shell).
- Headless Chromium exists at `/opt/pw-browsers` (Python `playwright` works) for browser checks. Seed a SQLite DB with `PYTHONPATH=backend`, run uvicorn on :8000 and `npx vite preview` on :4173 (the build defaults the API to http://localhost:8000).
- Frontend check: `cd webapp && npx tsc --noEmit && npm run build`.
- If this account has NO code-execution sandbox, say so to the owner before starting; do not write untested permission code blind.

## Still-open risks the owner knows about (do not fix unasked)
Migrations 0020-0025 not yet run on Supabase; Supabase private bucket + S3 env vars not set up yet (uploads fall back to local disk); phone numbers now get the +91 country code when sent (DEFAULT_COUNTRY_CODE) but one real WhatsApp/SMS send is still unchecked; Razorpay never run live; /admin/login has no lockout.
