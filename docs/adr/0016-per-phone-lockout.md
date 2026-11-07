# ADR-0016: Lock out guessable logins per phone, counted before the check

**Status:** Accepted

## Context
A 4-digit parent PIN has 10,000 values; the only brake was a per-IP limit (10 a minute), which an attacker spreads across IPs.

## Decision
`services/lockout.py` and table `auth_lockouts` count wrong tries **per phone** (not per account), with an atomic increment **before** the secret is checked so parallel guesses cannot all pass. 5 tries in 15 minutes locks for 15 minutes, doubling per repeat up to 24 hours. Scopes: parent PIN, student login, teacher login, institute login, admin login. A right secret, a teacher or admin reset, or a completed forgot-password clears it. OTP sending has its own database-backed caps (per phone per hour, per day in total, Indian numbers only).

## Consequences
A guessing attack on a target is bounded and unknown numbers look the same as known ones. Cost: anyone who knows a phone number can lock that person out for up to 24 hours; the global daily OTP ceiling can be used up to block real codes. Founders have no OTP reset; a server script clears the lock.

## Alternatives considered
Lock per account (rejected: reveals which phones exist, and `institute_id` can be changed to dodge it); CAPTCHA (not built).
