# Browser checks (real FastAPI + built frontend + Playwright)

How the UI was verified in the gap-audit sessions. Nothing here runs in CI; it is a manual check that
drives a real browser against a seeded SQLite DB. Needs: `pip install playwright httpx` and `playwright install chromium`.

```bash
# 1. build the frontend once
cd webapp && npm ci && npm run build && cd ..
# 2. seed a throwaway DB (pick the pair you want; the DB path is inside each seed script)
python scripts/e2e/notifications_seed.py          # -> /tmp/e2e2.db   (step2_seed.py -> /tmp/e2e.db)
# 3. API + built web app (DATABASE_URL must match the seed's DB)
cd backend && DATABASE_URL=sqlite:////tmp/e2e2.db JWT_SECRET=e2e-secret python -m uvicorn app.main:app --port 8000 &
cd ../webapp && npx vite preview --port 4173 --strictPort &
# 4. run the check (prints what it saw; screenshots go to /tmp/shots)
python scripts/e2e/notifications_check.py         # (step2_check.py for the step 2 pair)
```
- `step2_*`: teacher edit student, batch rename/delete (freelancer + institute admin), test delete.
- `notifications_*`: bell for student / parent (390 px, dark) / institute admin / institute teacher.
- `b5_*`: institute admin Classes & tests page (timetable, attendance roster, move, cancel, test delete; 390 px dark). Seed DB `/tmp/e2e5.db`. Start the API and `vite preview` in the SAME shell call as the check (they do not survive between calls).
- Both scripts print every HTTP >= 400; the only ones expected are listed in the matching HANDOFF section.
- Seeds create an un-normalised phone like `9100000001`; the check scripts log in with the same string.
- Seed once per run: the checks change data (cancel a class, mark rows read), so re-seed to repeat.
- `b6_*`: messaging (priority notices, platform-admin phone switch, teacher -> parent, student inquiry; 5 roles, 390 px dark). Seed DB `/tmp/e2e6.db` (the check also reads it to count phone sends). Needs the platform admin seeded by the script (`9000000001` / `pw1234`).
- `c11_*`: platform admin money view (subscription / paid to Wandor / student fees per institute and freelancer). Seed DB `/tmp/e2e11.db`; admin `9000000001` / `pw1234`.
- `g78_*`: audit items 7 + 8 (admin week grid + schedule a class; teacher writes to / answers a student; student sees it). Seed DB `/tmp/e2e78.db` (same world as `b5_*`). Start the API and `vite preview` in the SAME shell call as the check. Only expected 4xx: `/billing/me` 403.
