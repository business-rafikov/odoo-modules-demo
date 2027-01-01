# Architecture

## Flow

```
Upload or email
   -> Odoo's import framework            electronic invoices win: they are exact and free
   -> run "waiting" on the draft bill    the upload returns at once
   -> background job
        -> AI model <-> read-only tools  until the model hands in a proposal
        -> validation of the proposal
        -> draft bill is filled in
        -> checks -> anomalies
   -> approver: accept anomalies with a reason, approve or reject
   -> Odoo posts the bill only if the approval is valid
```

## Modules

| Module | Depends on | Purpose |
|---|---|---|
| `krafikov_ai_model_connector` | `base_setup` | Connections to AI models, usage limits, the loop of an agent. Knows nothing about invoices |
| `krafikov_account_bill_agent` | connector, `account` | Reading, checks, approval, interface |
| `krafikov_account_bill_agent_purchase` | bill agent, `purchase` | Comparison with purchase orders. Installs itself when Purchase is present |

## Who recognises the document?

The AI model itself. There is no separate OCR program.

| Document | Model that opens PDF files (default) | Model that only sees images | Model that only reads text |
|---|---|---|---|
| PDF with text | The PDF itself | Its text. Images of the pages if the text is unreadable, or if its script loses its order in PDF files (Arabic, Myanmar, Tamil and similar) | Its text, if readable |
| Scanned PDF | The PDF itself | Images of the pages | Not possible, clear message |
| JPG, PNG | The image | The image | Not possible, clear message |

## Main objects

| Object | Contents |
|---|---|
| `krafikov.ai.connection` | Provider, model, address, key, abilities |
| `krafikov.bill.agent.run` | One reading of a document: state, proposal, steps, tokens, attempts, message |
| `krafikov.bill.agent.anomaly` | One finding: type, severity, explanation, evidence, state, reason, person |
| `account.move` | Approval state, approver, time, fingerprint, latest run, highest severity |

Earlier runs of a bill stay as history. Only the latest one counts for the approval.

## The agent

- It can call `search_vendor`, `get_vendor_history`, `search_taxes`, `search_accounts`, `convert_date` and, with Purchase, `search_purchase_orders`. All of them only read, with the access rights of the responsible user and only in the company of the bill.
- It ends by calling `submit_bill`. Our code checks every value. Record IDs are accepted only if a search of the same run returned them.
- The responsible user is the person who uploaded the document. For emails it is the default approver.
- The database transaction is ended before the AI is asked, so no record is locked while it answers.
- A received answer is stored before it is applied. If applying it is interrupted, the AI is not asked and paid again.

| Problem | Result |
|---|---|
| AI overloaded or not reachable | New attempt later, with a doubling delay, up to the configured number |
| AI refuses, answers wrongly or reaches a limit | The bill stays an empty draft with a message; a person fills it in |
| Server stopped during a run | The run goes back into the queue |
| A person edited the bill meanwhile | Their values are kept, only the checks run |

## The approval

- The guard is in the one function that Odoo uses for every kind of posting, and also in direct changes of the state.
- A fingerprint (SHA-256) of everything that matters is stored with the approval: vendor, number, dates, currency, bank account, lines, taxes, accounts, analytic distribution, totals and linked order lines. If the bill no longer matches it, the approval is void.
- The approve button sends the fingerprint of what was on the screen. A change made by somebody else in the meantime is refused.
- Checks run again at the moment of approval. A new anomaly stops it.
- The approval fields cannot be written by any user, only by the buttons.
