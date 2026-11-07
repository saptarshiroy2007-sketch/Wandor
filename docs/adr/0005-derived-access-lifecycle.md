# ADR-0005: Derive account access from dates, do not store it

**Status:** Accepted

## Context
Accounts that stop paying must be limited then blocked, and paying must restore access immediately.

## Decision
`services/access.py` computes `active / grace / banned` from the subscription row on each request. Nothing is stored or scheduled. `ENFORCEMENT_START` blank turns it off. Admin bans are a separate flag.

## Consequences
Paying fixes state instantly, there is no cron to fail, and setting the release date cannot retroactively ban anyone. Cost: a few date calculations per request, and the state cannot be queried in SQL without repeating the maths (the admin list does it in Python).

## Alternatives considered
A nightly job that writes a status column (rejected: stale state, extra moving part).
