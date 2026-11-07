# ADR-0006: Fee payments go through a ledger

**Status:** Accepted

## Context
Fees can be part-paid, paid in cash, paid online twice, refunded or retried by webhooks. Mutating a paid flag directly cannot cope with these cases.

## Decision
Each payment is a `FeePayment` row. `fee_ledger` is the only writer of `FeeRecord.amount_paid` and `is_paid`, which are a cache recomputed from the rows. Capture is idempotent.

## Consequences
Replays, partial payments and refunds converge on the same answer. Cost: never update those columns anywhere else; legacy fee amounts are still rupee floats.

## Alternatives considered
Updating `is_paid` in place (rejected: not idempotent).
