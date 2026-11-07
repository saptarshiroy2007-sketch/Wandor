# Wandor documentation

Start with the repo [README](../README.md). Every document has an audience and an owner; if you cannot say who reads a page, delete it. **Docs are part of the change:** if you change code, change the page, and run `python -m scripts.gen_docs --check` from `backend/` before you commit (generated files must not drift).

**Sensitive:** [security.md](security.md) and [operations.md](operations.md) describe weaknesses and recovery steps. Keep the repository private.

| Need | Read | Audience | Owner |
|---|---|---|---|
| Set up and run locally | [development.md](development.md) | New developer | Lead dev |
| Understand the system | [architecture.md](architecture.md) | Developers | Lead dev |
| Find where code lives | [code-guide.md](code-guide.md) | Developers | Lead dev |
| Why was it built this way | [adr/](adr/README.md) | Developers | Lead dev |
| Business rules, plans, lifecycle | [business-rules.md](business-rules.md) | Founders, support, devs | Founders |
| Tables and columns | [database.md](database.md), generated [reference/database.md](reference/database.md) | Developers | Lead dev |
| Endpoints | [api.md](api.md), generated [reference/api.md](reference/api.md), [reference/openapi.json](reference/openapi.json) | Developers, integrators | Lead dev |
| Environment variables | generated [reference/configuration.md](reference/configuration.md) | Developers, ops | Lead dev |
| Run the tests | [testing.md](testing.md) | Developers | Lead dev |
| Ship and roll back | [deployment.md](deployment.md) | Whoever releases | Lead dev |
| Fix production | [operations.md](operations.md) | On call | Lead dev |
| Security posture | [security.md](security.md) | Developers, founders | Lead dev |
| What changed | [../CHANGELOG.md](../CHANGELOG.md) | Everyone | Lead dev |
| The short brief for a new AI session | [../START_HERE.md](../START_HERE.md) | AI sessions | Whoever last changed code |
| Session history and open items | [../HANDOFF.md](../HANDOFF.md) | Developers / AI sessions | Whoever last changed code |

## Generated vs hand-written
Files in `reference/` are produced from the code by `backend/scripts/gen_docs.py`. **Never edit them by hand**; change the code (or the settings descriptions in the script) and regenerate. Everything else is written by people and explains intent, decisions and non-obvious behaviour.

## Not written yet (add when needed)
User manuals and FAQs for teachers/students, a **privacy policy and terms** (Play Store, Razorpay and Meta all ask for the links), a support contact page, performance and security test reports, SLO dashboards, a CI pipeline (suggested in [testing.md](testing.md)), push-notification and Android build docs (those features do not exist yet).
