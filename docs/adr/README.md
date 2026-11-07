# Architecture Decision Records

**Audience:** developers. **Owner:** lead developer.

An ADR records *why* a significant choice was made, so nobody undoes it by accident. One file per decision, numbered, never rewritten: to change a decision, add a new ADR and mark the old one `Superseded by`.

| # | Decision | Status |
|---|---|---|
| 0001 | [Use Capacitor, not a native Android app](0001-capacitor-over-native.md) | Accepted |
| 0002 | [Store naive UTC, send with a trailing Z](0002-utc-timestamps.md) | Accepted |
| 0003 | [One scoping helper for tenant isolation](0003-tenant-scoping.md) | Accepted |
| 0004 | [A subscription belongs to an owner, not a user](0004-subscription-owner-model.md) | Accepted |
| 0005 | [Derive account access from dates, do not store it](0005-derived-access-lifecycle.md) | Accepted |
| 0006 | [Fee payments go through a ledger](0006-fee-payment-ledger.md) | Accepted |
| 0007 | [Razorpay Route for fees; the webhook is the source of truth](0007-razorpay-route-webhook.md) | Accepted |
| 0008 | [Screen pinning that flags, not prevents](0008-screen-pinning-lock.md) | Accepted |
| 0009 | [No permanent free plan: paid, buffer, grace, ban](0009-no-free-plan.md) | Accepted |
| 0010 | [A separate identity for the founders](0010-separate-platform-admin.md) | Accepted |
| 0011 | [Alembic owns the Postgres schema](0011-alembic-owns-postgres-schema.md) | Accepted |
| 0012 | [Firebase Cloud Messaging for push, database stays on Supabase](0012-fcm-for-push.md) | Deferred (not implemented) |
| 0013 | [Upgrade through a prorated Order, not Subscription update](0013-upgrade-via-order.md) | Accepted |
| 0014 | [Four roles; institute teachers see only assigned batches and no money](0014-roles-and-institute-teacher-scope.md) | Accepted |
| 0015 | [Uploaded files are private; hand out expiring signed links](0015-private-uploads-signed-links.md) | Accepted |
| 0016 | [Lock out guessable logins per phone, counted before the check](0016-per-phone-lockout.md) | Accepted |
| 0017 | [In-app notifications first; phone messages are opt-in per account](0017-in-app-first-phone-alerts-off.md) | Accepted |

## Adding one
Copy the newest file, give it the next number, fill Context / Decision / Consequences / Alternatives, and add a row above. Write one when a choice would be expensive to reverse or would surprise a new developer.
