# ADR-0003: One scoping helper for tenant isolation

**Status:** Accepted

## Context
Institutes and independent teachers share tables. A single missed filter would leak one customer's students to another.

## Decision
All tenant queries go through `app/scoping.py` (`owner_scope`, `student_test_scope`) rather than hand-written filters.

## Update
Institute teachers are narrowed further, to their assigned batches, by `teacher_scope` ([ADR-0014](0014-roles-and-institute-teacher-scope.md)).

## Consequences
Isolation is reviewable in one place and tested. Cost: new routers must remember to use it; reviewers check for it.

## Alternatives considered
Row-level security in Postgres (not chosen yet: the app uses one DB role and SQLite in dev); a separate schema per tenant (too heavy).
