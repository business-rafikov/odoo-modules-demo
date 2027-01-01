# 3. Decisions and status

Last updated: 2027-01-01. This page lets a new session continue without the earlier chat.

## Status

**On hold. Development has not started, and no module code exists.**

The repository and the cloud environment were renamed from `odoo-module-demo` to `odoo-modules-demo` on 2027-01-01.

| Waiting for the owner | Needed before |
|---|---|
| Final approval of the [plan](02-implementation-plan.md) | Start |
| Copyright holder's name for the licence | Phase 1 |
| Approval of phases 1-7, and an Anthropic API key entered through the secure form, never in chat or in the repository | Phase 8 |

## Agreed with the owner

| Topic | Decision |
|---|---|
| Odoo | Latest stable version, 20.0, free Community edition |
| Modules | Three: `ai_model_connector`, `account_bill_agent`, `account_bill_agent_purchase` |
| AI connector | Our own, in a separate reusable module; switches between external paid and local models. [Existing connectors](01-feasibility.md#are-there-free-ai-connectors-we-could-reuse) were compared first |
| Default model | The basic Haiku model (Claude Haiku 5.5) |
| Serious anomalies | An approver may override them with a written reason |
| Real AI testing | With Haiku, only as the last step and only after approval of all earlier phases |
| Licence | Proprietary |
| README | Business-oriented, with a documentation index and the warning that nothing was tested in real life or with real AI |
| Git | All work directly in `main`, in multiple commits, no separate branches |

## Proposed in the plan, explained to the owner

These become final with the approval of the plan.

| Topic | Proposal |
|---|---|
| Anomalies | Separate database records linked to a bill, shown mainly on the bill |
| Anomaly logic | Stays in the main module; extracted later only if another module needs it |
| Purchase add-on | Installs automatically when Purchase is present; reports differences and reuses Odoo's own order linking |
| Agent loop | Runs inside Odoo, not on a hosted agent service |

## Notes for the developer

- Security uses `ir.access.csv`. The older `ir.model.access.csv` and `ir.rule` no longer exist in 20.0.
- Uploads need `default_move_type='in_invoice'` in the context; otherwise Odoo creates a journal entry.
- Fill bills inside `_get_edi_creation()`, as used in the feasibility test.
- The test used Odoo from source (branch `20.0`), Python 3.12 and PostgreSQL 16. `python-ldap` and `psycopg2` did not build without system headers; `psycopg2-binary` worked and LDAP is not needed.
- The official `odoo:20.0` Docker image exists; it has not been tried yet.
