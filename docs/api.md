# API guide

**Audience:** anyone calling or changing the API (the web app, a future mobile wrapper, the founders' panel, a future integration). **Owner:** lead developer.
The endpoint list is **generated**: [reference/api.md](reference/api.md) (every endpoint, who may call it, an authorization matrix) and [reference/openapi.json](reference/openapi.json). Live, interactive docs: `/docs` (Swagger) and `/redoc` on a running server. This page covers the rules that apply to all of them.

## 1. Basics

| | |
|---|---|
| Base URL | `VITE_API_BASE_URL` (dev: `http://localhost:8000`) |
| Format | JSON in and out; file uploads are `multipart/form-data` |
| Health | `GET /health` -> `{"status":"alive"}` |
| Time | ISO 8601 UTC with a trailing `Z`. Send either; the server stores UTC. |
| Pagination | Only a few lists page. Admin directories: `limit` (default 100, max 500) and `offset`. Admin parent inbox: `limit` (default 20, max 100) and `offset`, returning `{items, total, limit, offset}`. Notifications: `limit` and `unread_only`. Everything else returns the whole (scoped) list. |
| Money | Integer **paise** in billing/invoice responses. Fee amounts in the fee endpoints are rupees (see [database.md](database.md#1-conventions-apply-to-every-table)). |
| IDs | UUID strings. A malformed id returns 404. |
| Versioning | **None** (no `/v1`). Installed mobile apps lag behind the server, so: only add optional fields and new endpoints; never rename or remove a field or change its meaning without first shipping an app update and waiting for it to roll out. |

## 2. Authentication

1. Log in with the endpoint for your role; the response is `{"access_token": "...", "token_type": "bearer"}`.
2. Send `Authorization: Bearer <token>` on every other call.
3. Tokens last 24 hours (`ACCESS_TOKEN_EXPIRE_MINUTES`). There are no refresh tokens; the app sends the user to login on 401.

| Role | Login endpoint | Credentials |
|---|---|---|
| teacher (freelance **or** institute teacher) | `POST /auth/login` | phone + password |
| institute_admin | `POST /auth/institute-login` | owner phone + password |
| student | `POST /auth/student-login` | phone + the PIN/password a teacher set; optional `student_id`/`institute_id` when a phone is shared |
| parent | `POST /auth/parent-login` | the **child's** phone + the parent PIN; same optional disambiguators |
| platform_admin (the founders, "super admin" in the UI) | `POST /admin/login` | founder phone + password |

Signup (`/auth/teacher-signup`, `/auth/institute-signup`) is a two-step flow: create, then `.../verify` with the one-time code sent over WhatsApp/SMS; `POST /auth/signup-resend` sends the code again (same cooldown and caps). Password reset (`/auth/password-reset/...`) uses the same OTP mechanism and always gives one generic answer, so it cannot be used to find out which phones have accounts. Only **10-digit Indian mobiles** receive codes (`OTP_INDIAN_NUMBERS_ONLY`); others get a 400 before anything is created.

**Wrong secrets lock out.** Every login counts wrong tries **per phone** (5 within 15 minutes by default), then answers **429** with a message saying how long and how to recover (doubling on repeats, capped at 24 hours). A right secret clears the count; so does a teacher/admin resetting a PIN or a completed forgot-password. The founder login has the same lock; the reset script clears it. See [security.md](security.md).

**Roles are strict.** Most endpoints accept exactly one role. The exceptions, shown in the Auth column of the reference: billing accepts a freelance teacher or an institute admin ("billing"); `/notifications/*` accepts any customer role ("inbox"); some endpoints are for **freelance teachers only**. A token for another role gets **401**. The founder token cannot reach customer endpoints and vice versa.

## 3. Authorization

The matrix of role x area is at the bottom of [reference/api.md](reference/api.md). Beyond the role, access is narrowed by tenant scope. Four layers:

| Who | Sees and changes |
|---|---|
| **Freelance teacher** (no institute) | Everything of their own: students, batches, classes, tests, fees, billing. Fully separate from institutes. |
| **Institute teacher** | Only the batches the institute admin **assigned** to them, plus the students, classes, attendance, tests and parent messages inside those batches. **No money** (fees, payments, receipts, billing all return 403) and no structure changes (add or delete students, create, rename or delete batches). A teacher with no assignments sees nothing. |
| **Institute admin** | Everything in their institute, including fees, billing, teacher assignments, oversight and announcements. |
| **Student / parent** | Own data (a parent: their child's) and their batch's classes and tests. |

The rules live in `app/scoping.py` ([ADR-0003](adr/0003-tenant-scoping.md), [ADR-0014](adr/0014-roles-and-institute-teacher-scope.md)). Ids outside your scope return **404, not 403**, so they can't be probed. In the reference, `teacher` means *any* teacher and scoping then narrows it for institute teachers; `freelance teacher` endpoints reject institute teachers outright. Several others reject them inline (add/delete student, batch create/rename/delete, creating a class, test or announcement without an assigned batch) with a 403 the generator cannot see, so read the router before assuming.

## 4. Errors

All errors are JSON `{"detail": ...}`. `detail` is a plain string except for 422, where it is a list.

| Status | Meaning | What the client does |
|---|---|---|
| 400 | Valid request, but the business rule says no (message explains) | Show `detail` |
| 401 | Missing, expired or wrong-role token; wrong login | Go to login |
| 402 | **Feature paused**: the account is in grace and this action (attendance, tests, analytics) is switched off | Show `detail`; point to Billing |
| 403 | Forbidden (for example an institute teacher touching money or structure). If header `X-Account-Status` is `banned_payment` or `banned_admin` the whole account is locked | Go to the locked screen; `X-Account-Can-Pay: 1` means the user can open Billing |
| 404 | Not found, or not in your scope, or malformed id | Show not-found |
| 409 | Conflict (duplicate, already done) | Show `detail` |
| 422 | Request body failed validation: `detail` is a list of `{loc, msg, type}` | Highlight fields |
| 429 | Rate limited, or a **login lockout** (`detail` says how long and how to recover) | Show `detail`; wait |
| 502 / 503 | An upstream (Razorpay, messaging) failed or is not configured | Retry later |

Cross-origin readable headers (CORS `expose_headers`): `X-Account-Status`, `X-Account-Can-Pay`, `Content-Disposition`. Which origins may call the API at all is `CORS_ORIGINS` (default `*`).

## 5. Rate limits

In-process, per logged-in user (per IP when anonymous), sliding 60-second window. Defaults: login 10/min per IP, signup/reset code requests 5/min per IP, create-order 10/min, billing subscribe/change 5/min, payment verify 20/min, student inquiry 5/min, teacher message 20/min, parent request 3/min. Tunable in [configuration](reference/configuration.md#rate-limits). Per-instance memory, so multiply by instance count.

Behind a reverse proxy every request seems to come from the proxy's IP, so all users would share one per-IP bucket. Set `RATE_LIMIT_TRUST_FORWARDED_FOR=true` **only** when exactly one trusted proxy is in front.

Separate from these, **message cost caps are stored in the database** and hold across workers and restarts: 5 codes per phone per hour, 1000 codes per rolling day in total (`OTP_MAX_PER_PHONE_PER_HOUR`, `OTP_MAX_PER_DAY_TOTAL`).

## 6. Webhooks and integrations

### Razorpay webhook: `POST /payments/webhook`

One URL for the whole Razorpay account (it allows only one). In the Razorpay dashboard set the URL, put the secret in `RAZORPAY_WEBHOOK_SECRET`, and enable at least: `payment.captured`, `order.paid`, `refund.processed`, `subscription.charged`, `subscription.activated`, `subscription.halted`, `subscription.cancelled`, `subscription.completed`.

What the code handles: every `subscription.*` event (updates the subscription; `subscription.charged` also issues the invoice), `payment.captured` and `order.paid` (fee/upgrade capture), `refund.processed` (ledger refund). Other events are acknowledged and ignored.

- **Security:** HMAC-SHA256 of the raw body must equal the `X-Razorpay-Signature` header, otherwise **400 `Invalid signature`**. If `RAZORPAY_WEBHOOK_SECRET` is blank the endpoint answers **503**, because an empty secret would let anyone forge a signature.
- **Idempotent:** each `X-Razorpay-Event-Id` is stored in `webhook_events`; a redelivery is acknowledged and not re-applied. Fee captures are also idempotent on the Razorpay payment id.
- **Order does not matter:** the browser's `/verify` call and the webhook both land in the same ledger function.
- The webhook is the **source of truth** for subscription state; `/billing/verify` only makes the UI update instantly.

### Outbound
WhatsApp Cloud API (templates), Twilio SMS, Razorpay REST (orders, subscriptions, Route transfers, fetch), and an S3-compatible bucket for uploads. All are called from the services layer; failures are logged and swallowed for notifications, surfaced as 502 for payment calls. Phone numbers are stored as bare 10 digits and get `DEFAULT_COUNTRY_CODE` (`91`) prepended on the way out.

## 7. Uploaded files

Files are **private**. The database stores a plain reference (`/uploads/<uuid>.pdf`); the API turns it into an **expiring signed link** on the way out (`UPLOAD_URL_TTL_SECONDS`, default one hour): in a test's `document_url` from `POST /tests/{id}/start`, and in `photo_url` on profile responses. Upload endpoints return both `url` (the plain reference to store) and `signed_url` (to display). With local storage the link is `GET /uploads/{name}?exp=&sig=` (HMAC; no valid signature, 403). With S3 it is a presigned URL to a private bucket. A locked test can outlast one link, so the client calls `/tests/{id}/start` again, which resumes the same attempt with a fresh link.

## 8. In-app notifications

`GET /notifications` (with `unread_count`), `GET /notifications/unread-count` (cheap; the bell polls it every 60 s while the tab is visible), `POST /notifications/{id}/read`, `POST /notifications/read-all`. Student and parent inboxes are separate even though both use the student's id. There is **no push**: a new item shows within about a minute.

## 9. Locked-account contract (important for client authors)

Every authenticated customer endpoint can return 403 with `X-Account-Status`. The web client's response interceptor (`webapp/src/api/client.ts`) redirects to `/account-locked`. During a payment-ban, **Billing endpoints still work for payers** (independent teachers and institute owners) so they can pay. Under an admin-ban nothing works, Billing included.

## 10. Changing the API

1. Change the router and `schemas.py`; add a test.
2. Run `python -m scripts.gen_docs` from `backend/` and commit the regenerated `docs/reference/*`.
3. If a field was renamed/removed or meaning changed, treat it as a breaking change (section 1, Versioning). The admin parent-inbox response once changed from a plain list to `{items, total, limit, offset}`; that is the kind of change to avoid.
