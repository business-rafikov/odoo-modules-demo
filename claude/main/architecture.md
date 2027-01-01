# Architecture

## Flow

![From the document to the posted bill](images/flow.svg)

The part with the model is described in [AI](ai.md). Without the agent, the flow begins at "checks", for the bills chosen in the [settings](installation.md#bill-checks).

An answer of the AI can take a minute, so an upload only puts the document into a queue and wakes the scheduled job *Bill Agent: read waiting documents*. The job also runs every hour. It takes the oldest documents first, puts those back whose reading was interrupted, and sets a later time if the AI service is down or the budget is used up. It never approves or posts a bill.

## Modules

![The modules and what each needs](images/modules.svg)

| Module | Depends on | Purpose |
|---|---|---|
| `krafikov_ai_model_connector` | `base_setup` | Connections to AI models, usage limits, the loop of an agent. Knows nothing about invoices |
| `krafikov_common` | `base` | What several modules need: the basis of all anomalies, comparison of names and numbers, digits of other scripts, conversion of calendars. Has no data and no interface. Installed together with the modules that need it |
| `krafikov_account_vendor_wallet` | `account`, common functions | Wallets and their verification, formats of addresses |
| `krafikov_account_bill` | `account`, common functions | What several modules need to know about bills: search for bills with the same number or file, which wallets were read on the document, and how many anomalies a bill has. Has no data and no interface |
| `krafikov_account_bill_check` | `account`, common functions, functions for bills, vendor wallets | Checks, anomalies, flags, approval, interface. Knows nothing about AI |
| `krafikov_account_bill_agent` | `account`, common functions, connector, vendor wallets, bill checks | Reading of documents. Hands its result to the checks |
| `krafikov_account_bill_nowpayments` | `account`, common functions, functions for bills, vendor wallets | Payouts in stablecoins. Needs no AI and no agent. Installed only on purpose |
| `krafikov_account_bill_check_purchase_link` | common functions, bill checks, `purchase` | One more check: comparison with purchase orders. Installs itself |
| `krafikov_account_bill_agent_purchase_link` | `purchase`, connector, bill agent, the one above | The agent looks up purchase orders. Installs itself |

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

### How Odoo learns the status

The scheduled job *Stablecoin payouts: update their status* asks NOWPayments every 5 minutes, and about a minute after a payout was requested. It never starts, approves or repeats a payment. If no payout is open, it contacts nobody.

| The payout is | The job |
|---|---|
| Waiting for the code, being sent, or failed | Asks for the status. Failed ones are included because NOWPayments may still send them |
| Unclear, because the answer to the request got lost | Searches for it at NOWPayments |
| "Being requested" for more than 10 minutes, for example after a restart of the server | Marks it as unclear and warns not to pay in another way |
| Finished | Stores the transaction and enters the payment of the bill. If that is not possible, it asks to register it by hand. In the simulation, the bill stays unpaid |

*Update Status* on a payout does the same at once.

NOWPayments can also report each change of status to a public address, a webhook that it calls IPN (`ipn_callback_url`). We do not use it:

| | Scheduled job | Webhook in addition |
|---|---|---|
| Status appears in Odoo | Within about 5 minutes | Usually within seconds. The transfer itself is not faster |
| Odoo must be reachable from the internet | No | Yes |
| To set up | Nothing | One more secret key, and rules in the firewall |
| Risk | No public address for payouts | Anybody can send forged messages to the address |

A webhook could not replace the job. After an error, NOWPayments repeats a message only a limited number of times, so a payout could stay "being sent" for ever. And a payout whose request got no answer must be searched for.

If a webhook is ever added, its message may only be a signal to ask NOWPayments for the status. Its content must never be trusted.
