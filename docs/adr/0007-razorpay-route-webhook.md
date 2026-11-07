# ADR-0007: Razorpay Route for fees; the webhook is the source of truth

**Status:** Accepted

## Context
Student fees belong to the teacher or institute, not Wandor. Browsers can close before reporting a payment.

## Decision
Student payments are Razorpay Orders with a Route transfer to the owner's linked account, set up by an operator script. Both `/verify` and the signed webhook call the same idempotent capture. Subscriptions also trust the webhook over the browser.

## Consequences
Money is never lost to a closed tab, and Wandor never holds student money. Cost: linked-account KYC is manual, and Razorpay's fee falls on the platform unless `FEE_PLATFORM_COMMISSION_BPS` is set.

## Alternatives considered
Collecting into Wandor's account and paying out ourselves (rejected: regulatory and trust burden).
