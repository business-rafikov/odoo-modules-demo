# Architecture

## Flow

![From the document to the posted bill](images/flow.svg)

The part with the model is described in [AI](ai.md). Without the agent, the flow begins at "checks", for the bills chosen in the [settings](installation.md#bill-checks).

## Modules

![The modules and what each needs](images/modules.svg)

| Module | Depends on | Purpose |
|---|---|---|
| `krafikov_ai_model_connector` | `base_setup` | Connections to AI models, usage limits, the loop of an agent. Knows nothing about invoices |
| `krafikov_common` | `base` | What several modules need: the basis of all anomalies, comparison of names and numbers, digits of other scripts, conversion of calendars. Has no data and no interface. Installed together with the modules that need it |
| `krafikov_account_vendor_wallet` | `account`, common functions | Wallets and their verification, formats of addresses, search for duplicates |
| `krafikov_account_bill_check` | common functions, vendor wallets | Checks, anomalies, flags, approval, interface. Knows nothing about AI |
| `krafikov_account_bill_agent` | common functions, connector, bill checks | Reading of documents. Hands its result to the checks |
| `krafikov_account_bill_nowpayments` | common functions, vendor wallets | Payouts in stablecoins. Needs no AI and no agent. Installed only on purpose |
| `krafikov_account_bill_check_purchase_link` | common functions, bill checks, `purchase` | One more check: comparison with purchase orders. Installs itself |
| `krafikov_account_bill_agent_purchase_link` | bill agent, the one above | The agent looks up purchase orders. Installs itself |
| `krafikov_account_bill_agent_nowpayments_link` | bill agent, payouts | The wallet that the agent read counts before a payout. Installs itself |

If the bill agent is uninstalled, the bills it read keep their anomalies and still need their approval. Documents it had not read yet are marked as failed.

## Main objects

| Object | Contents |
|---|---|
| `krafikov.ai.connection` | Provider, model, address, key, abilities |
| `krafikov.ai.usage` | Tokens of one task. The budgets are compared with their sum. Deleted after 400 days |
| `krafikov.bill.check` | One check of a bill: state, what was read from the document, message. The agent adds steps, tokens and attempts |
| `krafikov.finding` | What both kinds of anomalies below have in common, and how they are opened, closed and reopened. Has no table of its own |
| `krafikov.bill.anomaly` | One finding: type, severity, explanation, evidence, state, reason, person |
| `krafikov.partner.wallet` | Wallet of a vendor: network, address, memo, who verified it and how |
| `account.move` | Approval state, approver, time, fingerprint, latest check, highest severity, flag |
| `krafikov.stablecoin.payout` | One payment of one bill: address, coin, amounts, state, people, references |
| `krafikov.stablecoin.payout.anomaly` | One finding before a payout |

Earlier checks of a bill stay as history. Only the latest one counts for the approval.

## The approval

- The guard is in the one function that Odoo uses for every kind of posting, and also in direct changes of the state.
- A fingerprint (SHA-256) of everything that matters is stored with the approval: vendor, number, dates, currency, bank account, lines, taxes, accounts, analytic distribution, totals and linked order lines. If the bill no longer matches it, the approval is void.
- The approve button sends the fingerprint of what was on the screen. A change made by somebody else in the meantime is refused.
- Checks run again at the moment of approval. A new anomaly stops it.
- The approval fields cannot be written by any user, only by the buttons.

## Stablecoin payouts

![States of a stablecoin payout](images/payout-states.svg)

- The simulation replaces the client of NOWPayments and uses no network. Its payouts do not count as earlier payments for live ones.
- Payouts are written only by their own methods. Users have no write access, and payouts cannot be deleted.
- Approvals of one company wait for each other, so that two duplicates cannot pass at the same moment.
