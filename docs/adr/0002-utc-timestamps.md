# ADR-0002: Store naive UTC, send with a trailing Z

**Status:** Accepted

## Context
Users are in India but servers and databases are not, and mixing time zones is a classic source of wrong class times.

## Decision
Every stored datetime is naive UTC. The API serialises with a `Z` suffix (`UtcOut`) and accepts offsets (`UtcIn`). Clients convert to local time for display. The fee reminder hour is also UTC.

## Consequences
No ambiguity in the database. Cost: every new datetime field must use the schema types, and humans must remember `FEE_REMINDER_HOUR` is UTC (9 = 14:30 IST).

## Alternatives considered
Timezone-aware columns (rejected: SQLite dev DB does not keep zones); storing IST (rejected: breaks if users are elsewhere).
