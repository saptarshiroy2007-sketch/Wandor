# ADR-0013: Upgrade through a prorated Order, not Subscription update

**Status:** Accepted

## Context
Razorpay's subscription-update API refuses UPI mandates, which many customers use.

## Decision
'Upgrade now' charges the prorated difference as a one-off Order (`services/upgrades.py`); the subscription plan changes at cycle end. Downgrades are scheduled for cycle end.

## Consequences
Works for UPI and cards. Cost: two payment objects per upgrade to reconcile; the webhook handles both.

## Alternatives considered
Subscription update API (rejected: fails for UPI).
