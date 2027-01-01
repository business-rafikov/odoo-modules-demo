# 2. Implementation plan

Status: **proposed, waiting for approval.** No module code exists yet. Background: [feasibility check](01-feasibility.md).

## What the user gets

1. A supplier invoice (PDF, JPG or PNG) is uploaded or emailed to Odoo.
2. In the background, the agent reads it, looks up the vendor, past bills, taxes and purchase orders, and fills in the draft bill.
3. Checks run and list anomalies, each with a severity, an explanation and the evidence.
4. A person compares the draft with the original, corrects it, then approves or rejects it.
5. Only after approval can the bill be posted. Payment stays in Odoo's normal process.

## Rules the module must never break

| Rule | How it is enforced |
|---|---|
| No covered bill is posted without a person's approval | Check in `account.move._post()`, and in `create()` / `write()` for direct changes of `state` through the API. Applies to auto-post, scheduled jobs and superuser code too |
| Approval covers exactly what was seen | A fingerprint of vendor, reference, dates, currency, lines, taxes and bank account is stored; any change cancels the approval |
| The AI cannot change accounting data | Its tools only read. It submits a proposal, which our code validates and writes to the draft |
| The AI cannot create vendors or trust bank accounts | It can only suggest them; a person acts |
| Text in an invoice is never an instruction | Invoice content is treated as data, and with read-only tools an injected instruction has nothing to trigger |
| Calculations do not depend on the AI | Totals, duplicates and bank checks are plain Python |

## Architecture

```
Upload / email
   -> account.move._get_edi_decoder()   ranked below every e-invoice format
   -> bill.agent.run (queued)           the upload returns at once
   -> ir.cron worker
        -> agent loop <-> read-only tools
        -> validated proposal -> draft bill
        -> anomaly rules
   -> person: approve / reject -> _post() check -> posted
```

### Modules

| Module | Depends on | Purpose |
|---|---|---|
| `account_bill_agent` | `account` | Agent, checks, approval |
| `account_bill_agent_purchase` | the above and `purchase`; installs automatically | Purchase order lookup and comparison |

### Data

| Model | Contents |
|---|---|
| `bill.agent.run` | Bill, source file, state (queued, running, done, failed), proposal, tool log, model, tokens, error |
| `bill.agent.anomaly` | Run, rule code, severity, explanation, evidence, source (rule or AI), resolution and reason |
| `account.move` (extended) | Approval state, approver, time, fingerprint, links to runs and anomalies |

### Agent

- **Model:** Claude Opus 5.6 (`claude-opus-5-6`), configurable, through the official `anthropic` Python SDK.
- **Loop:** runs inside Odoo on the Messages API, with limits on turns, tokens and time. Anthropic's hosted Managed Agents is the alternative. It is in beta, keeps session history, and would need an agent set up in every customer's account, which suits an installable module less well.
- **Tools:** `search_vendor`, `get_vendor_history`, `search_taxes`, `search_accounts`, `search_purchase_orders`, `submit_bill`. Lookups use the access rights and company of the responsible user.
- **Failures:** temporary errors are retried. A refusal, an invalid answer or a timeout leaves a normal empty draft with a clear message, so the invoice is never lost.
- **No key needed for tests:** the client sits behind a small interface with a scripted replacement for automated tests and the demo.

### Anomaly rules

| Code | Trigger | Severity |
|---|---|---|
| `DUPLICATE` | Same vendor and reference, or same date and amount (Odoo's own check) | Blocking |
| `BANK_CHANGED` | Bank account differs from those known for the vendor | Blocking |
| `TOTAL_MISMATCH` | Lines, tax and total do not add up, or the draft differs from the printed total | Blocking |
| `VENDOR_UNKNOWN` | No confident vendor match | Blocking |
| `VAT_MISMATCH` | VAT number is invalid or differs from the vendor's | Warning |
| `AMOUNT_UNUSUAL` | Far from the vendor's usual amount; works from 3 bills, Odoo's own check from 10 | Warning |
| `DATE_SUSPICIOUS` | Future, very old, or due before the invoice date | Warning |
| `PO_MISMATCH` | Price or quantity differs from the purchase order, or it is already billed | Warning |
| `LOW_CONFIDENCE` | The agent is unsure about a field | Warning |
| `AI_OBSERVATION` | Anything else the agent noticed, labelled as its opinion | Information |

A blocking anomaly can be resolved by an approver, who must give a written reason.

### Access

- **Invoicing users** upload, correct and ask for another run.
- **Bill Approvers** (new group) approve, reject and resolve blocking anomalies.
- **Settings**, per company: require a different person to approve than the one who uploaded (off by default), and cover imported e-invoices as well (off by default).
- The API key comes from the server environment or a system parameter that only administrators can read. It is never logged.

### User interface

Standard Odoo list, form and search views, plus one small OWL component that shows anomalies and evidence next to Odoo's existing document preview. Filters: *Waiting for approval*, *With anomalies*, *Agent failed*.

## Phases

| # | Phase | Done when |
|---|---|---|
| 1 | Module skeleton, models, `ir.access` security, settings, CI | Installs cleanly on 20.0; access tests pass |
| 2 | Approval check and fingerprint | Tests show every posting route is blocked without approval |
| 3 | Intake, background worker, scripted client | Upload and email both reach a filled draft without network access |
| 4 | Claude client and tools | Errors, refusals, limits and injected instructions are tested |
| 5 | Anomaly rules and purchase module | Each rule has a triggering and a non-triggering test |
| 6 | Interface, demo data, evaluation | Browser test covers upload to approval; accuracy and cost measured on about 12 synthetic invoices |
| 7 | Documentation and README | Business README with a full index of `/claude` |

Approval comes before AI on purpose: the safety rule is in place before anything can fill a bill.

## Standards

| Area | Standard |
|---|---|
| Odoo | Official 20.0 coding guidelines; `ruff` with the configuration from Odoo's 20.0 branch |
| Python | PEP 8, PEP 257, Python 3.12 or newer |
| JavaScript | ECMAScript modules, OWL, Odoo's JavaScript guidelines |
| XML | Well-formed XML 1.0; Odoo view inheritance and naming rules |
| PostgreSQL | 16 or newer; the ORM first, otherwise parameterized `SQL()` objects |
| Invoice fields and arithmetic | EN 16931, the European e-invoice standard |
| Licence | LGPL-3, the same as Odoo Community |

## Documentation to be written

Architecture, installation and configuration, user guide, anomaly reference, security and privacy, testing and evaluation, development guide.

## Costs, privacy and limits

- **Odoo is free, AI usage is not.** Rough estimate: $0.05-0.15 per invoice at $4 / $20 per million input / output tokens. Phase 6 measures it. Cheaper models can be selected.
- **Invoices are sent to Anthropic.** Claude Opus 5.6 requires 30-day data retention; with zero retention, Claude Opus 5.5 can be used.
- **Hosting:** needs a server where Python packages can be installed.
- **Out of scope for version 1:** automatic payment, multi-level approval, customer invoices, other AI providers, fully offline reading.
- **Needed from the owner:** an Anthropic API key for the phase 6 evaluation. Everything before that works without one.
