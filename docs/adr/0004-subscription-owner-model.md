# ADR-0004: A subscription belongs to an owner, not a user

**Status:** Accepted

## Context
Institutes pay for all their teachers; independent teachers pay for themselves. Students never pay Wandor.

## Decision
`Subscription` rows are keyed by an owner (an institute, or an independent teacher). `services/subscriptions.py` resolves the owner for any user and `effective_plan` is the single place that picks the plan.

## Consequences
Institute teachers inherit the institute's plan and limits. Cost: code must resolve the owner first and never read plan data off a user.

## Alternatives considered
Per-user subscriptions (rejected: institute teachers would each need to pay).
