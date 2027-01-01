# AI bill agent for Odoo

**Supplier invoices read by AI, checked by rules, approved by people, and paid by bank or in stablecoins.** For Odoo 20.0, free Community edition.

> **Warning: these modules have never been tested in real life, no testing with real AI models has been performed, and no real payment has ever been made.** Automated tests use simulated AI answers and simulated payments only. Do not use them with real accounting data or real money without your own testing.

![A bill with a changed bank account and a red flag](claude/main/images/bill.png)

## The problem

Typing supplier invoices into the accounts is slow, and mistakes are expensive: an invoice paid twice, a wrong amount, or money sent to a fraudster who changed the bank account on a copied invoice. With stablecoins there is no bank to call: once sent, the money is generally gone.

## What the agent does

1. **Reads** the invoice that was uploaded or emailed, as PDF, photo or scan.
2. **Drafts** the bill with vendor, dates, lines, taxes and accounts, based on earlier bills of the same vendor.
3. **Warns** about duplicates, changed bank accounts and wallet addresses, wrong totals, unknown vendors, unusual amounts and differences from the purchase order. Each warning shows what was expected and what was found. Yellow and red flags show what to look at first, by rules you set for severity, number of anomalies and amount.
4. **Waits.** Nothing is posted until a person has approved exactly what they see.

## Invoices in nine languages, as PDF or picture

| | |
|---|---|
| **Languages** | English, Portuguese, Russian, Arabic, Amharic, Chinese, Myanmar, Tamil, Vietnamese |
| **Documents** | PDF files, scans, and photos (JPG, PNG), uploaded or sent by email |

No separate text recognition software is needed, and your staff do not have to type foreign scripts. Local digits are read, and Ethiopian and Hijri dates are converted. How well real AI models read each language has not been measured yet.

## Stablecoin payments that cannot be undone

Paying suppliers in USDT or USDC is fast and works across borders. But a transfer generally cannot be reversed, and a wallet address says nothing about its owner. One forged invoice or one double payment is a final loss. So the checks come **before** the money leaves:

| Check before every payout | What it prevents |
|---|---|
| The wallet is new, or changed since the last payment | Paying a fraudster who "has a new wallet" |
| The wallet on the invoice differs from the one saved for the supplier | Forged or manipulated invoices, including addresses that look almost the same |
| The bill looks like one that was already paid, by bank or in stablecoins | Paying twice |

![A stablecoin payout that was stopped because of its wallet](claude/main/images/payout.png)

- **Each finding stops the payout** until an approver has written down why it is acceptable.
- **Money only goes to wallets your staff have verified**, never to an address taken from an invoice.
- **Two people and a code:** one prepares, another approves and enters the security code of the payment provider.
- **Limits per payout and per day** that nobody can override while paying.
- **Simulation first:** the module starts without sending anything.

Payments run through [NOWPayments](https://nowpayments.io), where you need an account. **This function was never tested with real payments.** See the [user guide](claude/main/user-guide.md#pay-in-stablecoins) and [what is and is not protected](claude/main/security-and-privacy.md#stablecoin-payouts).

## Why it is different

| | |
|---|---|
| **People decide** | The AI can only read and propose. Any change after an approval cancels it |
| **Rules check the AI** | Totals, duplicates and bank accounts are verified by calculation, not by the AI |
| **Your choice of AI** | An external service such as Claude, or a local model that keeps invoices on your own server. Never changed silently |
| **Costs under control** | Limits on answers, tokens, time and size on one settings page |
| **Your rules** | Own settings pages for the AI, for flags and approval, for wallets and for payouts |
| **Independent parts** | Checks, payouts and AI can each be used without the others |
| **No Enterprise licence** | Works with the free Community edition |

## Use only what you need

Each part works on its own. Parts that are installed together connect by themselves.

| You want | Install | AI needed |
|---|---|---|
| Supplier invoices read by AI, checked and approved | `krafikov_account_bill_agent` | Yes |
| Only the anomaly checks, flags and approval, for bills entered by hand or imported | `krafikov_account_bill_check` | No |
| Only payments in stablecoins, with all checks before the money leaves | `krafikov_account_bill_nowpayments` | No |
| Only a register of verified vendor wallets | `krafikov_account_vendor_wallet` | No |
| Only a connection to AI models for your own modules | `krafikov_ai_model_connector` | Yes |

Odoo adds what is missing, for example the wallet register for payouts. Three small connecting modules, whose names end in `_link`, install themselves: `krafikov_account_bill_check_purchase_link` and `krafikov_account_bill_agent_purchase_link` if you use Purchase, and `krafikov_account_bill_agent_nowpayments_link` if you use both the agent and payouts.

Without the agent, nobody reads the invoice for you: the person who prepares a payout enters the wallet printed on it, and the checks of printed totals are not available.

## Good to know

- An external AI service receives the whole invoice and some data about your vendors. See [security and privacy](claude/main/security-and-privacy.md).
- The usage fee of the AI service is yours. It has not been measured yet.
- The agent can be wrong, and a bill without warnings can still contain a mistake. Its output is not accounting, tax or legal advice.
- Bills entered by hand are checked when somebody asks for it, or always if you switch that on. Payments by bank are not checked.
- Rules and taxes for payments in stablecoins differ between countries. Ask your advisers first.

## Documentation

### Main

| Page | For |
|---|---|
| [User guide](claude/main/user-guide.md) | People who upload and approve bills |
| [Anomaly reference](claude/main/anomalies.md) | What each warning means |
| [Installation and configuration](claude/main/installation.md) | Administrators |
| [Security and privacy](claude/main/security-and-privacy.md) | Administrators, auditors, data protection |
| [Architecture](claude/main/architecture.md) | Technical readers |
| [Software Bill of Materials](claude/main/sbom.md) ([CycloneDX](claude/main/sbom.cdx.json)) | Security and legal review |

### Development

| Page | Contents |
|---|---|
| [Status](claude/dev/status.md) | What is done and what comes next |
| [Development](claude/dev/development.md) | Extension points, checks before a commit |
| [Testing](claude/dev/testing.md) | What was and was not tested |
| [Implementation plan](claude/dev/implementation-plan.md) | The approved plan |
| [Feasibility](claude/dev/feasibility.md) | Market and technical check |

### Decisions

[Overview](claude/decisions/README.md): [product and modules](claude/decisions/product-and-modules.md), [AI connector](claude/decisions/ai-connector.md), [anomalies and approval](claude/decisions/anomalies-and-approval.md), [stablecoin payouts](claude/decisions/stablecoin-payouts.md), [languages](claude/decisions/languages.md), [origin of code and libraries](claude/decisions/code-origin-and-licences.md), [way of working](claude/decisions/way-of-working.md)

## Licence

Proprietary, for review only. See [LICENSE](LICENSE). Any other use needs a written agreement.
