# ADR-0010: A separate identity for the founders

**Status:** Accepted

## Context
The founders need to see and act on all accounts, and must not mix with tenant data or tokens.

## Decision
`platform_admin` is its own table, login (`/admin/login`) and token role, with `/admin/*` routes only and an audit log. Created only by a server script.

## Consequences
A tenant token can never reach admin routes. Cost: a second login path to secure; no MFA yet.

## Alternatives considered
A flag on teachers (rejected: a founder would also be a tenant user).
