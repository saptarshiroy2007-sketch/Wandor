# Security

**Audience:** developers and the founders. **Owner:** lead developer.
**Handling:** this page describes weaknesses. Keep the repo private; do not publish this file or paste it into public issues.

## 1. What we protect

| Data | Class | Why it matters |
|---|---|---|
| Student names, phones, class and attendance records (many are **minors**) | Personal, high | Child privacy; India's DPDP Act applies to children's data |
| Fee records, payments, GST invoices | Financial | Money and tax records; invoices must be retained |
| Password hashes, OTPs, JWTs | Secret | Account takeover |
| Razorpay keys and webhook secret, `JWT_SECRET`, Twilio/Meta tokens, S3 keys | Secret | Money movement, impersonation |
| Test papers, profile photos and uploaded documents | Internal | Leaked papers ruin a test; photos identify people (some are minors) |
| Messages between teachers, parents and students, and parent requests | Personal | Free text about children |
| Audit log of founder actions | Internal | Accountability |

Card and UPI details never touch Wandor; Razorpay Checkout handles them.

## 2. Threat model (summary)

| Threat | Mitigation today | Residual risk |
|---|---|---|
| One tenant reads another's data | Every query goes through `owner_scope` / `student_test_scope` ([ADR-0003](adr/0003-tenant-scoping.md)); cross-tenant tests in the suite | A new query that forgets the scope. Review every new router for it |
| Role confusion (student token used as teacher) | `role` claim checked by each `get_current_<role>` dependency | Low |
| Password / PIN guessing (a 4-digit parent PIN has only 10,000 values) | bcrypt; per-IP login limit (`RATE_LIMIT_LOGIN_PER_MIN`, 10); **per-phone lockout** for every login incl. the founders (5 wrong tries in 15 min, then 15 min doubling to 24 h), counted *before* the check so parallel guesses cannot all pass ([ADR-0016](adr/0016-per-phone-lockout.md)) | Anyone who knows a phone number can lock that person out for up to 24 h by guessing wrong (see risks). The IP limiter is in-memory |
| OTP abuse (SMS pumping, running up the message bill) | 10-minute TTL, 60-second cooldown (counts any code sent, so burning one cannot buy a free resend), 5 wrong guesses burn a code, **5 codes per phone per hour and 1000 per rolling day in total, stored in the database**, Indian mobiles only, per-IP request limit | The daily ceiling is global: an attacker can use it up and block real codes until it eases |
| Forged payment confirmation | HMAC signature verified on `/verify`; webhook signature verified; blank webhook secret returns 503 | Keep secrets private |
| Double-counting a payment | Idempotent `fee_ledger.capture` | Low |
| Founder account compromise | Separate `platform_admin` identity, only `/admin` routes, audit log | No MFA yet |
| Stolen JWT | 24-hour expiry | No refresh/revocation; token in `localStorage` is readable by any XSS |
| Cheating in tests | Screen-pinning flags leaving ([ADR-0008](adr/0008-screen-pinning-lock.md)) | A determined student can exit; it is evidence, not prevention |
| Malicious upload | Size (25 MB, photos 5 MB) and declared-type (PDF/PNG/JPEG) limits in `routers/uploads.py`; files served with `nosniff` and private caching | The type check trusts the client's declared content type |
| Test paper or photo link leaked or guessed | Files are **private**: the DB holds a plain reference and the API signs an **expiring** link (default 1 hour) on the way out; the local-disk route checks an HMAC (key derived from `JWT_SECRET`); S3 uses presigned URLs to a private bucket ([ADR-0015](adr/0015-private-uploads-signed-links.md)) | A signed link works for anyone who has it until it expires; the bucket must really be private; presigned links against Supabase Storage are unverified |
| An institute teacher reads another batch's data or touches money | `teacher_scope` on every read/write path, money endpoints and structure changes return 403, ids outside scope are 404 ([ADR-0014](adr/0014-roles-and-institute-teacher-scope.md)); `test_roles_scoping.py` covers it | A new endpoint that forgets the scope. Review each new router for it |
| Phone messages used to run up a bill | Phone alerts are **off per account by default** and only a founder can flip them; student inquiries and teacher-to-student messages never go to phones | No quota or billing for phone messages exists; with the switch on, sends are unlimited. Switching it is not written to the audit log |
## 3. Authentication

- Five login endpoints, one per role (teachers, both freelance and institute, share one); each issues a JWT `{sub, role, exp}` signed HS256 with `JWT_SECRET`, 24 hours (`ACCESS_TOKEN_EXPIRE_MINUTES`).
- Passwords: bcrypt. Teacher/institute signup and password reset are by phone OTP.
- A parent token's `sub` is the **child's** student id (`role: parent`).
- The platform admin is a separate table and login (`/admin/login`), so a tenant token can never reach `/admin`.
- Founder logins are created only from the server: `python -m scripts.create_platform_admin`. There is no signup endpoint for them.
- The token is kept in `localStorage` (24 hours). That is acceptable for a wrapped app but means any future script-injection bug leaks sessions; moving to httpOnly cookies needs CORS and CSRF work. Recorded as an owner decision, accepted for launch.
- Wrong tries are counted **per phone** (not per account), so a number with no account behaves exactly like one with an account and changing `institute_id`/`student_id` in the request cannot dodge the counter. A teacher or admin resetting a PIN, or a completed forgot-password, lifts the lock. Founders have no OTP reset: `scripts/create_platform_admin.py` clears the lock.
- Password reset always returns one generic answer, so it cannot reveal which phones have accounts.

## 4. Authorization (RBAC)

The per-endpoint matrix is generated: **[reference/api.md](reference/api.md#authorization-matrix)**. In summary:

| Role | May call |
|---|---|
| freelance teacher | their own students, batches, classes, tests, fees, billing, messages |
| institute teacher | only their **assigned batches'** students, classes, attendance, tests, parent and student messages; **no fees, payments, billing, add/delete student, batch create/rename/delete** |
| institute_admin | the institute's data, teachers and their assignments, fees, billing, oversight, announcements |
| student | own timetable, tests, attendance, fees, announcements, messages and inquiries |
| parent | the child's data, fee payment, requests and messages |
| platform_admin | `/admin/*` only (never tenant data endpoints) |
| any customer role | `/notifications/*` (their own bell) |
| public | `/health`, login/signup/OTP, signup resend, payment webhook (signature-checked) |

A locked account gets 403 on everything except what it needs to pay ([business-rules.md](business-rules.md#3-access-lifecycle)).

## 5. Secrets policy

- Never in git, zips, screenshots or chat. `.env`, `google-services.json`, keystores and service-account files are git-ignored; check before sharing a zip.
- Production secrets live in the host's secret store; rotation and ownership: [deployment.md](deployment.md#3-secrets-management).
- `JWT_SECRET` must be long and random (at least 32 bytes). Rotating it signs everyone out.
- If a secret leaks: rotate it first, then investigate. Razorpay keys and webhook secret are changed in their dashboard and in the host together.
- `VITE_*` values ship to every browser and phone. Never put a secret in one.

## 6. Secure coding rules

1. Every new endpoint gets an explicit auth dependency and, if it touches tenant data, the scoping helper. The generated API reference shows each endpoint's auth, so a missing one is easy to spot in review.
2. Validate all input with a Pydantic schema; never build SQL by string; use SQLAlchemy.
3. Money only changes through `fee_ledger` or the subscription services.
4. Never log secrets, tokens, OTPs or full phone numbers.
5. New dependency: pin it in `requirements.txt`; read why before adding.
6. Background notification code must never raise into the request.
7. Add a test for the unhappy path (wrong role, wrong tenant, locked account).

## 7. Audit logging

Founder actions (ban, lift, extend grace) are written to the audit table with who, what, target and time and are visible in `/admin`. **Flipping an account's phone-alert switch is not logged** (the table is keyed by subscription). Tenant actions are not audit-logged beyond normal records, and admin replies to parents carry no admin identity. Application logs go to stdout; retention is whatever the host keeps.

## 8. Known risks (accepted for now)

| # | Risk | Severity | Fix |
|---|---|---|---|
| 1 | `CORS_ORIGINS` defaults to `*` | Medium | Set the real origins before launch. The token is a header, not a cookie, so `*` is not a CSRF hole by itself |
| 2 | JWT in `localStorage`, 24 h, no refresh or revocation | Medium | Owner decision (httpOnly cookie + CSRF work, or a token version to invalidate sessions) |
| 3 | In-memory per-IP rate limiter; behind a proxy it needs `RATE_LIMIT_TRUST_FORWARDED_FOR=true` | Medium | Set the flag with exactly one proxy; Redis before more than one instance. (OTP and lockout counters are already in the database) |
| 4 | Anyone who knows a phone number can lock that parent, student, teacher or institute owner out for up to 24 h; the OTP daily ceiling can be used up to block real codes | Medium | Teacher/admin reset or Forgot password lifts it; add a per-IP daily cap stored in the database if seen |
| 5 | Local-disk uploads on a real host are lost on redeploy; a public bucket would defeat the signed links | Medium | `STORAGE_BACKEND=s3` with a private bucket; verify one presigned link on the real provider |
| 6 | No MFA for founders | Medium | TOTP for `platform_admin` |
| 7 | No quota for phone messages | Medium (cost) | Build quota and extras billing, or keep the switch off |
| 8 | No privacy policy or terms in the app, while it holds children's data, phone numbers and fee records | High (legal, store listings) | Write and link them from the landing page and signup |
| 9 | Unverified signups leave junk rows; the minimum PIN length is 4 | Low | Purge job; consider 6 digits |
| 10 | Screen lock only flags, and is not yet in an app | Low (by design) | Generate the Android project; MDM tier if a customer needs it |
| 11 | No automated dependency or vulnerability scan; no pentest or security test report | Low | Dependabot or `pip-audit` / `npm audit` in CI; an OWASP ZAP baseline before paying customers |
| 12 | The embedded PDF viewer's iframe has no sandbox attribute decision yet (HANDOFF F4f) | Low | Test on a real Android and iPhone browser before changing |

## 9. Vulnerability reporting and incident response

- Anyone who finds an issue should email the founders (add the real address here: **TODO, owner: founders**). A visible support contact for customers is also still to be set up.
- Response: confirm, contain (rotate secrets, disable the affected feature; note that blanking `ENFORCEMENT_START` only affects billing lockouts and is not a security control), fix, deploy, then write a short postmortem ([operations.md](operations.md#5-incident-response)).
- If personal data may have been exposed, tell the founders immediately; notification duties under DPDP may apply.

## 10. Compliance

Not formally assessed. Things the founders should settle before launch: a privacy policy and terms (students are minors, so parental consent wording), data retention and deletion on request, GST invoice retention, who files GST for the invoices the app generates, and Razorpay's and Meta's merchant requirements.
