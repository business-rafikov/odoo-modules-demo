# 3. Status

Last updated: 2027-01-01. This page lets a new session continue without the earlier chat. What was agreed is in [decisions](decisions/README.md).

**The owner approved the plan on 2027-01-01. Phases 1-7 are in development.** Real AI has not been called.

| Waiting for the owner | Needed before |
|---|---|
| Copyright holder's name for the licence | Release |
| Approval of phases 1-7, and an Anthropic API key entered through the secure form, never in chat or in the repository | Phase 8 |

## Notes for the developer

- Security uses `ir.access.csv`. The older `ir.model.access.csv` and `ir.rule` no longer exist in 20.0.
- Uploads need `default_move_type='in_invoice'` in the context; otherwise Odoo creates a journal entry.
- Fill bills inside `_get_edi_creation()`, as used in the feasibility test.
- Development uses Odoo from source (branch `20.0`), Python 3.12 and PostgreSQL 16. `python-ldap` and `psycopg2` did not build without system headers; `psycopg2-binary` worked and LDAP is not needed.
- The official `odoo:20.0` Docker image exists; it has not been tried yet.
