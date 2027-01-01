# Implementation plan

> The modules were later split further, so that each works alone. The present list is in [product and modules](../decisions/product-and-modules.md#independence-of-the-modules) and in the [architecture](../main/architecture.md#modules).

Status: **approved by the owner on 2027-01-01. Phases 1-7 are implemented, phase 8 waits for the owner.** This page is the plan as approved; where it differs from [architecture](../main/architecture.md) or the [anomaly reference](../main/anomalies.md), those are right. Background: [feasibility check](feasibility.md). Agreements: [decisions](../decisions/README.md). Progress: [status](status.md).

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
   -> krafikov.bill.agent.run (queued)           the upload returns at once
   -> ir.cron worker
        -> agent loop <-> read-only tools
        -> validated proposal -> draft bill
        -> anomaly rules
   -> person: approve / reject -> _post() check -> posted
```

### Modules

| Module | Depends on | Purpose |
|---|---|---|
| `krafikov_ai_model_connector` | `base_setup` | Connects to external or local AI models; not specific to invoices, so other modules can reuse it |
| `krafikov_account_bill_agent` | `krafikov_ai_model_connector`, `account` | Agent, anomalies, approval |
| `krafikov_account_bill_agent_purchase` | `krafikov_account_bill_agent`, `purchase`; installs automatically when both are present | Reports price, quantity and already-billed differences. Reuses the bill-to-order linking that Community already has |

All three are part of this project and this repository; none is included in Odoo. Customers install `krafikov_account_bill_agent`; Odoo adds the connector by itself.

Anomalies stay in the main module because most of their logic is about bills. The general part is kept apart from the bill rules in the code, so that it can be extracted later if another module needs it.

The purchase add-on is separate because an Odoo dependency is mandatory. If the main module depended on `purchase`, every customer would have to install the Purchase app, even those who never use purchase orders. With the split:

| Customer has | Result |
|---|---|
| Invoicing only | Main module works; no purchase order checks |
| Invoicing and Purchase | Odoo installs the add-on by itself; the `PO_MISMATCH` check and order lookup appear |
| Purchase removed later | The add-on is removed with it; the main module keeps working |

### Data

| Model | Contents |
|---|---|
| `krafikov.bill.agent.run` | Bill, source file, state (queued, running, done, failed), proposal, tool log, model, tokens, error |
| `krafikov.bill.agent.anomaly` | Run, rule code, severity, explanation, evidence, source (rule or AI), resolution and reason |
| `account.move` (extended) | Approval state, approver, time, fingerprint, links to runs and anomalies |

### Agent

- **Model:** Claude Haiku 5.5 (`claude-haiku-5-5`) by default, for testing. Configurable; see [AI connector](#ai-connector).
- **Loop:** runs inside Odoo, with limits on turns, tokens and time. Anthropic's hosted Managed Agents is the alternative. It is in beta, keeps session history, and would need an agent set up in every customer's account, which suits an installable module less well.
- **Tools:** `search_vendor`, `get_vendor_history`, `search_taxes`, `search_accounts`, `submit_bill`; the purchase add-on adds `search_purchase_orders`. Lookups use the access rights and company of the responsible user.
- **Failures:** temporary errors are retried. A refusal, an invalid answer or a timeout leaves a normal empty draft with a clear message, so the invoice is never lost.
- **No key needed for tests:** a scripted provider replaces the AI in automated tests and the demo.

### AI connector

Lives in `krafikov_ai_model_connector`. The agent talks to one internal interface. An administrator chooses the provider and model in the settings, per company, without code changes.

| Provider | For | How |
|---|---|---|
| Anthropic | External, paid. **Default**, with Claude Haiku 5.5 | Official `anthropic` SDK |
| OpenAI-compatible | Local models (Ollama, vLLM, LM Studio and similar) and other paid services | Chat Completions format at a configurable address |
| Scripted | Automated tests and demo | No network |

- **Different abilities:** each configuration states whether its model accepts PDFs, images and tool calls. When PDFs are not accepted, the module sends the extracted text, or page images for scans. A model without tool calls cannot run the agent and is rejected with a clear message.
- **Same safety for all:** every provider's answer goes through the same validation, rules and approval.
- **No silent switching:** if a local model fails, the invoice is never sent to an external service instead.
- **Addresses:** only administrators can set the server address.

### Where anomalies appear

The anomaly records are the single source. Everything else displays or refers to them.

| Place | Content | Purpose |
|---|---|---|
| **On the bill** (main place) | Banner with the count and highest severity, and a panel listing each anomaly with evidence next to the original document | Decide with everything in view |
| Bill list | Severity badge and filters | Find the bills that need attention |
| Chatter, internal note | One summary per run, and each approval, rejection or override with its reason | Permanent history |
| Activity for the approver | One "Approve vendor bill" task per bill | Notification without one message per anomaly |

An anomaly is its own database record (`krafikov.bill.agent.anomaly`) linked to one bill; a bill can have any number of them. Each run adds new records. Records from earlier runs stay as history, and only those from the latest run count for approval.

Anomalies are never written into the bill's own notes or lines, and they are internal only: a vendor with portal access must not see them.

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
| `PO_MISMATCH` | Price or quantity differs from the purchase order, or it is already billed (purchase add-on) | Warning |
| `LOW_CONFIDENCE` | The agent is unsure about a field | Warning |
| `AI_OBSERVATION` | Anything else the agent noticed, labelled as its opinion | Information |

**Blocking** means the bill cannot be approved while the anomaly is open. It closes in one of two ways:

1. The data is corrected and the check no longer triggers.
2. An approver decides it is acceptable and writes why, for example "Vendor confirmed the new account by phone". The reason, name and time are stored with the anomaly and in the chatter.

Warnings and information do not prevent approval.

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
| 1 | Skeletons of the three modules, proprietary licence, models, `ir.access` security, settings, CI | Installs cleanly on 20.0; access tests pass |
| 2 | Approval check and fingerprint | Tests show every posting route is blocked without approval |
| 3 | Intake, background worker, scripted client | Upload and email both reach a filled draft without network access |
| 4 | AI connector (Anthropic and OpenAI-compatible) and tools | Against simulated servers only: switching providers, errors, refusals, limits and injected instructions are tested |
| 5 | Anomaly rules and purchase module | Each rule has a triggering and a non-triggering test |
| 6 | Interface and demo data | Browser test covers upload to approval with the scripted provider |
| 7 | Documentation and README | Business README with a full index of `/claude` and the untested warning |
| 8 | **Last step:** test with real Claude Haiku 5.5 | Starts only after the owner has approved phases 1-7. Accuracy and cost measured on about 12 synthetic invoices. The README warning is then updated to state what was tested |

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
| Licence | Proprietary `LICENSE` file, with `Other proprietary` in the Odoo manifests. No Odoo source code is copied into the modules, because Odoo itself is LGPL-3 |

## Costs, privacy and limits

- **Usage cost:** rough, unmeasured estimate of well under $0.01 per invoice with Claude Haiku 5.5, at $0.10 / $0.50 per million input / output tokens. Local models have no usage fee but need suitable hardware.
- **Accuracy:** smaller and local models may misread more, especially scans. Nothing has been measured.
- **Privacy:** external providers receive the invoice. With a local model it stays on the company's own servers.
- **Hosting:** needs a server where Python packages can be installed.
- **Out of scope for version 1:** automatic payment (later added for stablecoins at the owner's request, always with a person's approval, see [decision](../decisions/stablecoin-payouts.md)), multi-level approval, customer invoices, provider interfaces beyond the two listed.
- **Needed from the owner:** an Anthropic API key, for phase 8; it is never committed to the repository. Work is committed directly to `main`, in several small commits per phase.

## Required README warning

> **Warning: this module has never been tested in real life, and no testing with real AI models has been performed.** Automated tests use simulated AI answers only. Do not use it with real accounting data without your own testing.
