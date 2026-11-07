# ADR-0011: Alembic owns the Postgres schema

**Status:** Accepted

## Context
`create_all()` once built tables on production ahead of Alembic, causing `DuplicateTable` failures and mislabelled revisions.

## Decision
On Postgres only Alembic changes the schema. `create_all()` is for disposable SQLite dev. Never `alembic stamp` to silence an error.

## Consequences
Schema history is trustworthy. Cost: every model change needs a migration; test the migration chain.

## Alternatives considered
Keep `create_all()` everywhere (rejected: caused the incident).
