# Installation and configuration

> The modules were never tested in real life or with real payments, and only twice with real AI and invented documents. Use a test database. See [testing](../dev/testing.md).

## Requirements

- Odoo 20.0 Community with a chart of accounts, Python 3.12 or newer, PostgreSQL 16 or newer.
- A server on which Python packages can be installed. Odoo Online does not allow this.
- At least one background worker (`--max-cron-threads` of 1 or more, which is the default).
- With several workers, `--limit-time-real-cron` must be higher than the time limit of one task (see [usage limits](#usage-limits)).

## Installation

1. Install the two libraries in the Python environment of Odoo. Only the AI connector needs them:

   ```bash
   pip install -r requirements.txt
   ```

2. Add this repository to the `addons_path` of Odoo and restart it.
3. In *Apps*, choose *Update Apps List*, search for "Krafikov" and install [what you need](../../README.md#use-only-what-you-need).

The bill agent in a database with demo data shows four ready examples, which need no AI.

## AI connection

*Settings > AI Connector*. Only administrators can open it.

| To use | Do this |
|---|---|
| Claude (default: Claude Haiku 5.5) | Open the connection and enter the API key. Or leave the field empty and set the environment variable named in *API Key Variable* on the server |
| A local model (Ollama, vLLM, LM Studio) | *Manage AI connections*, new connection, provider *OpenAI-compatible*, address such as `http://localhost:11434/v1`, name of the model. Switch off *Reads PDF* or *Reads Images* if the model cannot do it. Tool calls are required |
| The demo without AI | Select the scripted connection |

Then select the connection on the settings page. Each company can have its own.

## Usage limits

All on *Settings > AI Connector*:

| Limit | Default | Applies to |
|---|---|---|
| Answers, tokens, time of one task | 12 / 200,000 / 100 s | One document |
| Attempts and first delay after temporary failures | 3 / 5 min | One document |
| File size and PDF pages | 15 MB / 50 | One document |
| Output tokens and waiting time | 16,000 / 60 s | One answer of the connection |

### Budgets

Limits for all documents of a company together, on the same page:

| Budget | Default |
|---|---|
| Tokens per hour | 1,000,000 |
| Tokens per day | 5,000,000 |
| Tokens per month | 50,000,000 |

- Input and output tokens count together. 0 means no limit.
- When a budget is used up, no new document is read until the next hour, day or month begins. The documents wait and nothing is lost. A higher budget takes effect at once.
- A document that is being read is finished, so a budget can be exceeded by about the limit of one document.
- Days and months follow the time zone in the contact of the company, or UTC if none is set.
- Administrators get a message, at most once a day for each kind of budget.

The page shows what has been used. *Settings > AI Connector > AI Usage* lists every task. Budgets count tokens, not money, because prices differ between models. Also set a spending limit at the AI provider.

## Bill agent

*Settings > Bill Agent*, per company:

| Setting | Default | Meaning |
|---|---|---|
| Bill Agent | on | Read uploaded and emailed documents |
| Read Important Values Twice | on | [Confirm](ai.md#important-values-are-confirmed) invoice number, bank account and total. Uses more tokens for images and Arabic documents |

## Bill checks

*Settings > Bill Checks*, per company:

| Setting | Default | Meaning |
|---|---|---|
| Bills to Check | Only bills for which somebody asks | Or also imported electronic invoices, or all new vendor bills. Every checked bill needs an approval. Bills read by the agent are always checked |
| Default approver | empty | Gets the tasks; if empty, the first user with the right |
| Separate Bill Approver | off | The person who uploaded or entered a bill cannot approve it |
| Automatic Flags | see [anomalies](anomalies.md#flags) | Yellow and red flags according to severity, number of anomalies and amount |

**If you use the bill checks without the agent, choose here which bills are checked.** Otherwise somebody has to press *Check* on each one.

## Vendor wallets

*Settings > Vendor Wallets*: *Separate Wallet Verifier* is on by default. The person who entered or last changed a wallet then cannot verify it. For a vendor shared by several companies, the strictest setting counts.

## Stablecoin payouts

> **No real payment was ever made with this module.** Before you use it, pay a very small amount to a wallet of your own.

The module starts in simulation: all steps work, nothing is sent, and bills stay unpaid.

*Settings > Stablecoin Payouts* describes every step. For live payouts:

| Where | What |
|---|---|
| NOWPayments | An account only for this purpose, with Custody activated and a balance in the stablecoins you pay with |
| NOWPayments | The public IP address of your Odoo server on the whitelist |
| NOWPayments | Each verified wallet of a vendor on the whitelist |
| NOWPayments | Two-step authentication with an app. Leave it on for payouts |
| Odoo, *Accounting journals* | A journal of the type *Bank* for the balance at NOWPayments |
| Odoo, settings page | API key, email and password, or the environment variables `KRAFIKOV_NOWPAYMENTS_API_KEY`, `KRAFIKOV_NOWPAYMENTS_EMAIL` and `KRAFIKOV_NOWPAYMENTS_PASSWORD` |
| Odoo, settings page | *Test Connection*, then the mode *Live* |

| Setting | Default |
|---|---|
| Separate payout approver | on |
| Limit per payout / within 24 hours | 1,000 / 5,000 in the currency of the company |
| Allowed deviation of the rate | 2% |
| Validity of a quote | 30 minutes |
| Coins | USDT on Tron, Ethereum, BNB Smart Chain, Polygon, Solana; USDC on Ethereum, Polygon, Solana. Others can be added with their NOWPayments code |

Check with your advisers whether and how you may pay in stablecoins, and how to account for them.

Copies of the database for tests must be made with Odoo's *neutralize* option. It deletes the credentials and switches payouts to simulation. It also deletes the AI keys and archives all real AI connections, so a copy sends no invoice to an AI.

## Access rights

| Right | Can |
|---|---|
| Invoicing | Upload, correct, read again, see anomalies |
| Wallet Verifier (*Settings > Users*, section Vendor Wallets) | Also verify wallets. Included in the next two rights |
| Bill Approver (section Bill Checks) | Also approve, reject and accept anomalies. The administrator has it from the start |
| Payout Approver (section Stablecoin Payouts) | Also approve payouts, accept their anomalies and enter the code. The administrator has it from the start |
| Read-only accounting | See everything, change nothing |
