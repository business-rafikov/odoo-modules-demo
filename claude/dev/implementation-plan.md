# Implementation plan

Approved by the owner on 2027-01-01. This page keeps only the phases and the standards. Everything else in the approved plan has been implemented, and is described where it belongs. The full text is in the git history (commit `e84424f`).

| Looking for | See |
|---|---|
| Modules, objects, approval | [Architecture](../main/architecture.md) |
| AI, tools, models | [AI](../main/ai.md) |
| Checks and severities | [Anomaly reference](../main/anomalies.md) |
| What was agreed, and why | [Decisions](../decisions/README.md) |
| Progress | [Status](status.md) |

## Phases

| # | Phase | Done when |
|---|---|---|
| 1 | Skeletons of the three modules, proprietary licence, models, `ir.access` security, settings, CI | Installs cleanly on 20.0; access tests pass |
| 2 | Approval check and fingerprint | Tests show every posting route is blocked without approval |
| 3 | Intake, background worker, scripted client | Upload and email both reach a filled draft without network access |
| 4 | AI connector (Anthropic and OpenAI-compatible) and tools | Against simulated servers only: switching providers, errors, refusals, limits and injected instructions are tested |
| 5 | Anomaly rules and purchase module | Each rule has a triggering and a non-triggering test |
| 6 | Interface and demo data | Browser test covers upload to approval with the scripted provider |
| 7 | Documentation and README | Business README with a full index of `/claude` and the untested warning |
| 8 | **Last step:** test with real Claude Haiku 5.5 | See [testing](testing.md#phase-8-test-with-real-ai) |

Approval comes before AI on purpose: the safety rule is in place before anything can fill a bill.

## Standards

| Area | Standard |
|---|---|
| Odoo | Official 20.0 coding guidelines; `ruff` with our own configuration and the one of Odoo's 20.0 branch |
| Python | PEP 8, PEP 257, Python 3.12 or newer |
| JavaScript | ECMAScript modules, OWL, Odoo's JavaScript guidelines |
| XML | Well-formed XML 1.0; Odoo view inheritance and naming rules |
| PostgreSQL | 16 or newer; the ORM first, otherwise parameterized `SQL()` objects |
| Invoice fields and arithmetic | EN 16931, the European e-invoice standard |

## Out of scope for version 1

Approval in several levels, customer invoices, and AI services with other interfaces than the [two supported](../main/ai.md#models).
