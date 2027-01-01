# AI-assisted supplier invoice checking and stablecoin payments for Odoo

**From the invoice to the payment: AI reads supplier invoices, rules look for errors and fraud, people approve, and the money leaves by bank or in stablecoins.** For Odoo 20.0, free Community edition.

> **Warning: this product has never been tested in real life, and no real payment has ever been made. Real AI was tested only twice, with one model and the same 23 invented documents.** All other tests use simulated AI answers and simulated payments. Do not use it with real accounting data or real money without your own testing.

## The problem

Typing supplier invoices is slow, and a wrong or forged invoice costs money. A bank can sometimes stop or recall a transfer. **A stablecoin transfer generally cannot be reversed**, and a wallet address says nothing about its owner. An error that nobody noticed on the invoice then becomes a final loss.

| What goes wrong | How the product protects you |
|---|---|
| **Forged payment details:** a copied invoice with another bank account or wallet, sometimes an address that looks almost the same | Compares them with those known for the vendor, and blocks the bill. Before a payout, the wallet on the invoice must match the saved one |
| **"We have a new wallet":** a fraudster asks for payment to another address | Stops the payout if the wallet is new, or changed since the last payment |
| **Paid twice:** the same invoice arrives again, or was already paid in another way | Finds duplicate bills. Before a payout, also looks for payments already made, by bank or in stablecoins |
| **Wrong amounts:** totals that do not add up, unusual amounts, differences from the purchase order | Calculates again, and compares with earlier bills and orders |
| **Unknown vendor, or a VAT number that does not fit** | Warns before the bill is approved |
| **Typing errors and foreign scripts** | AI fills in the bill from a PDF or picture in nine languages. A person checks it next to the original |

Each finding shows what was expected and what was found. Serious ones stop the bill or the payout until an approver has written down why they are acceptable.

## How it works

1. **Read.** An invoice arrives by upload or email, as PDF, photo or scan. AI reads it and drafts the bill with vendor, dates, lines, taxes and accounts, based on earlier bills of the same vendor.
2. **Check.** Rules look for the problems above. Yellow and red flags show what to look at first, by limits you set for severity, number of anomalies and amount.
3. **Approve.** No bill read by AI is posted until a person has approved exactly what they see.
4. **Pay.** By bank, with Odoo's normal process, or in stablecoins. For stablecoins, Odoo automatically checks each payout three times by fixed rules, without AI: when one person prepares it, when a second person approves it, and just before the money leaves.

![A stablecoin payout, stopped because the wallet is new and differs from the one on the invoice](claude/main/images/payout.png)

## Invoices in nine languages, as PDF or picture

| | |
|---|---|
| **Languages** | English, Portuguese, Russian, Arabic, Amharic, Chinese, Myanmar, Tamil, Vietnamese |
| **Documents** | PDF files, scans, and photos (JPG, PNG), uploaded or sent by email |
| **Calendars** | 1. Gregorian<br>2. Ethiopian, 13 months, 7 or 8 years behind the Gregorian one<br>3. Hijri (Islamic), arithmetic version<br>4. Minguo (Republic of China calendar, used in Taiwan) |

No separate text recognition software is needed, and your staff do not have to type foreign scripts. Local digits are read.

Ethiopian, Hijri and Minguo dates are converted to Gregorian ones for you. The AI reads the date, and fixed rules do the conversion: 1 Meskerem 2019 becomes 11 September 2026. Each converted date is marked with the original, so that the approver can compare it. Hijri dates can differ by a day from the official calendar, which follows the moon.

**Test with real AI:** in the second of two runs, Claude Haiku 5.5 read 97% of the fields correctly in 23 invented documents. Every wrong number or name was marked as uncertain. PDF files were read better than images, and small images in the Myanmar script were not reliable. The person who approves must still compare the bill with the document. Real scans and photos, and Hijri and Minguo dates, were not tested with real AI. See the [results](claude/dev/testing.md#results-of-2027-01-01).

## Stablecoin payments under control

Paying suppliers in USDT or USDC is fast and works across borders. Because nobody can take a payment back, the protection comes **before** the money leaves:

- **Money only goes to wallets your staff have verified**, never to an address taken from an invoice.
- **Two people and a code:** one prepares, another approves and enters the security code of the payment provider.
- **Limits per payout and per day** that nobody can override while paying.
- **Simulation first:** payouts start in a mode that sends nothing.

Payments run through [NOWPayments](https://nowpayments.io), where you need an account. **This function was never tested with real payments.** See the [user guide](claude/main/user-guide.md#pay-in-stablecoins) and [what is and is not protected](claude/main/security-and-privacy.md#stablecoin-payouts).

## Why it is different

| | |
|---|---|
| **People decide** | The AI can only read and propose. Any change after an approval cancels it |
| **Rules check the AI** | Totals, duplicates and bank accounts are verified by calculation, not by the AI |
| **Your choice of AI** | An external service such as Claude, or a local model that keeps invoices on your own server. Never changed silently |
| **Costs under control** | Budgets per hour, day and month, and limits for each document, on one settings page |
| **Your rules** | Own settings pages for the AI, for flags and approval, for wallets and for payouts |
| **Independent parts** | Checks, payouts and AI can each be [used without the others](#use-only-what-you-need) |
| **No Enterprise licence** | Works with the free Community edition |

## Use only what you need

The product consists of modules that can be installed separately. Each works on its own, and those installed together connect by themselves. For everything described above, install the first and the third.

| You want | Install | AI needed |
|---|---|---|
| Supplier invoices read by AI, checked and approved | `krafikov_account_bill_agent` | Yes |
| Only the anomaly checks, flags and approval, for bills entered by hand or imported | `krafikov_account_bill_check` | No |
| Only payments in stablecoins, with all checks before the money leaves | `krafikov_account_bill_nowpayments` | No |
| Only a register of verified vendor wallets | `krafikov_account_vendor_wallet` | No |
| Only a connection to AI models for your own modules | `krafikov_ai_model_connector` | Yes |

Odoo adds what is missing, for example the wallet register for payouts. Modules whose names end in `_link` [connect others with Odoo's Purchase app](claude/main/architecture.md#modules) and install themselves.

Without the agent, nobody reads the invoice for you, so [some checks](claude/main/anomalies.md) are not available.

## Good to know

- An external AI service receives the whole invoice and some data about your vendors. See [security and privacy](claude/main/security-and-privacy.md).
- The usage fee of the AI service is yours. See the [measurement](claude/main/ai.md#cost-and-quality).
- The agent can be wrong, and a bill without warnings can still contain a mistake. Its output is not accounting, tax or legal advice.
- Bills entered by hand are checked when somebody asks for it, or always if you switch that on. Payments by bank are not checked.
- Rules and taxes for payments in stablecoins differ between countries. Ask your advisers first.

## Documentation

### Main

| Page | For |
|---|---|
| [User guide](claude/main/user-guide.md) | People who upload and approve bills |
| [AI](claude/main/ai.md) | What the AI does and does not do, its tools and models |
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
| [Implementation plan](claude/dev/implementation-plan.md) | Phases and standards |
| [Feasibility](claude/dev/feasibility.md) | Market and technical check |

### Decisions

[Overview](claude/decisions/README.md): [product and modules](claude/decisions/product-and-modules.md), [AI connector](claude/decisions/ai-connector.md), [anomalies and approval](claude/decisions/anomalies-and-approval.md), [stablecoin payouts](claude/decisions/stablecoin-payouts.md), [languages](claude/decisions/languages.md), [origin of code and libraries](claude/decisions/code-origin-and-licences.md), [way of working](claude/decisions/way-of-working.md)

## Licence

Proprietary, for review only. See [LICENSE](LICENSE). Any other use needs a written agreement.

Odoo, Claude, NOWPayments and other names are trademarks of their owners. This project is independent of them and not endorsed by them.
