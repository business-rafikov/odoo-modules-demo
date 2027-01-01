# Architecture

## Flow

```
Upload or email
   -> Odoo's import framework            electronic invoices win: they are exact and free
   -> check "waiting" on the draft bill    the upload returns at once
   -> background job
        -> AI model <-> read-only tools  until the model hands in a proposal
        -> validation of the proposal
        -> draft bill is filled in
        -> checks -> anomalies
   -> approver: accept anomalies with a reason, approve or reject
   -> Odoo posts the bill only if the approval is valid
```

Without the agent, the flow begins at "checks": for bills for which somebody asks, for imported electronic invoices, or for all new bills.

## Modules

```
krafikov_ai_model_connector     krafikov_account_vendor_wallet
             \                     /                      \
              \     krafikov_account_bill_check   krafikov_account_bill_nowpayments
               \         /              :                     :
          krafikov_account_bill_agent   :                     :
                        :               :                     :
                 connecting modules, installed by Odoo when both sides are present
```

| Module | Depends on | Purpose |
|---|---|---|
| `krafikov_ai_model_connector` | `base_setup` | Connections to AI models, usage limits, the loop of an agent. Knows nothing about invoices |
| `krafikov_account_vendor_wallet` | `account` | Wallets and their verification, formats of addresses, comparison of names and numbers, basis of anomalies, search for duplicates |
| `krafikov_account_bill_check` | vendor wallets | Checks, anomalies, flags, approval, interface. Knows nothing about AI |
| `krafikov_account_bill_agent` | connector, bill checks | Reading of documents. Hands its result to the checks |
| `krafikov_account_bill_nowpayments` | vendor wallets | Payouts in stablecoins. Installed only on purpose |
| `krafikov_account_bill_check_purchase_link` | bill checks, `purchase` | One more check: comparison with purchase orders. Installs itself |
| `krafikov_account_bill_agent_purchase_link` | bill agent, the one above | The agent looks up purchase orders. Installs itself |
| `krafikov_account_bill_agent_nowpayments_link` | bill agent, payouts | The wallet that the agent read counts before a payout. Installs itself |

If the bill agent is uninstalled, the bills it read keep their anomalies and still need their approval. Documents it had not read yet are marked as failed.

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
| `krafikov.bill.check` | One check of a bill: state, what was read from the document, message. The agent adds steps, tokens and attempts |
| `krafikov.bill.anomaly` | One finding: type, severity, explanation, evidence, state, reason, person |
| `krafikov.partner.wallet` | Wallet of a vendor: network, address, memo, who verified it and how |
| `account.move` | Approval state, approver, time, fingerprint, latest check, highest severity, flag |
| `krafikov.stablecoin.payout` | One payment of one bill: address, coin, amounts, state, people, references |
| `krafikov.stablecoin.payout.anomaly` | One finding before a payout |

Earlier checks of a bill stay as history. Only the latest one counts for the approval.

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

## Stablecoin payouts

```
posted bill + verified wallet
   -> waiting for approval     quote, checks
   -> approve                  other person, limits, checks again
   -> being requested          stored in the database before the request leaves
        -> refused             back to waiting for approval
        -> no clear answer     unclear: searched at NOWPayments, never requested again
   -> waiting for the code     answer compared with the approval
   -> code entered             checks again, state at NOWPayments compared again
   -> being sent               status asked every five minutes
   -> sent                     hash stored, payment of the bill entered
```

- "Failed" is not final at NOWPayments, so it blocks a new payout. Only "finished" and "rejected" are final.
- The simulation replaces the client of NOWPayments and uses no network. Its payouts do not count as earlier payments for live ones.
- Payouts are written only by their own methods. Users have no write access, and payouts cannot be deleted.
- Approvals of one company wait for each other, so that two duplicates cannot pass at the same moment.
- The module uses `requests`, which Odoo already contains, and adds no library.
