# ADR-0014: Four roles; institute teachers see only assigned batches and no money

**Status:** Accepted

## Context
Institute teachers could see every batch of the institute and all fee and billing data, because every read used the institute-wide scope. The `is_owner` teacher flag was a hidden second admin that bypassed batch assignments. The owner decided the roles and who may do what.

## Decision
Names are final: **Super admin** (the founders), **Institute admin**, **Institute teacher**, **Freelance teacher**. An institute teacher is limited to their assigned batches on every read and write path (`scoping.teacher_scope`), gets 403 on all money and billing (`auth.get_current_freelance_teacher`, `forbid_institute_teacher`) and on structure changes (add or delete students, batch create/rename/delete), and needs an assigned batch to create a class, test or announcement. Parent requests go to the batch's teachers and the institute admin. `is_owner` was removed (migration 0022). The teacher dashboard is role-aware rather than a third dashboard; the UI only hides things, the API enforces them. Out-of-scope ids are 404.

## Consequences
One scoping model, tested for cross-batch leakage. Cost: an institute teacher with no assigned batch sees nothing (a former owner-teacher is in that state after 0022 until assigned); a new endpoint must use `teacher_scope`; a batch-less row is admin-only.

## Alternatives considered
A separate third dashboard for institute teachers (rejected: duplicates screens); hiding things in the UI only (rejected: the API stayed open).
