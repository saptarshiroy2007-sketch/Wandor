# ADR-0009: No permanent free plan: paid, buffer, grace, ban

**Status:** Accepted

## Context
Messages (WhatsApp/SMS) cost money, and a permanent free tier gives little reason to pay.

## Decision
After the trial, accounts must pay. Unpaid accounts get a 3-day buffer, 15 days of limited access, then a ban. Limits for the `free` plan still exist in `plans.py` but behave as lapsed once enforcement is on.

## Consequences
Clear revenue model. Cost: founders must confirm whether the total is 15 or 18 days and handle support for banned institutes.

## Alternatives considered
A permanent free tier (not chosen; revisit if the founders want one).
