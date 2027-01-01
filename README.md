# AI bill agent for Odoo

**Supplier invoices read by AI, checked by rules, approved by people.** For Odoo 20.0, free Community edition.

> **Warning: these modules have never been tested in real life, and no testing with real AI models has been performed.** Automated tests use simulated AI answers only. Do not use them with real accounting data without your own testing.

![A bill with a changed bank account](claude/main/images/bill.png)

## The problem

Typing supplier invoices into the accounts is slow, and mistakes are expensive: an invoice paid twice, a wrong amount, or money sent to a fraudster who changed the bank account on a copied invoice.

## What the agent does

1. **Reads** the invoice that was uploaded or emailed, as PDF, photo or scan.
2. **Drafts** the bill with vendor, dates, lines, taxes and accounts, based on earlier bills of the same vendor.
3. **Warns** about duplicates, changed bank accounts, wrong totals, unknown vendors, unusual amounts and differences from the purchase order. Each warning shows what was expected and what was found.
4. **Waits.** Nothing is posted until a person has approved exactly what they see.

## Why it is different

| | |
|---|---|
| **People decide** | The AI can only read and propose. Any change after an approval cancels it |
| **Rules check the AI** | Totals, duplicates and bank accounts are verified by calculation, not by the AI |
| **Your choice of AI** | An external service such as Claude, or a local model that keeps invoices on your own server. Never changed silently |
| **Many languages** | Made for English, Portuguese, Russian, Arabic, Amharic, Chinese, Myanmar, Tamil and Vietnamese invoices, with local digits and calendars |
| **Costs under control** | Limits on answers, tokens, time and size on one settings page |
| **No Enterprise licence** | Works with the free Community edition |

## The modules

| Module | For |
|---|---|
| `krafikov_account_bill_agent` | The agent, the checks and the approval. Install this one |
| `krafikov_ai_model_connector` | Connection to AI models. Installed automatically, and reusable by other modules |
| `krafikov_account_bill_agent_purchase` | Comparison with purchase orders. Installed automatically if you use Purchase |

## Good to know

- An external AI service receives the whole invoice and some data about your vendors. See [security and privacy](claude/main/security-and-privacy.md).
- The usage fee of the AI service is yours. It has not been measured yet.
- The agent can be wrong, and a bill without warnings can still contain a mistake. Its output is not accounting, tax or legal advice.
- Bills entered by hand and payments are not checked.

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

[Overview](claude/decisions/README.md): [product and modules](claude/decisions/product-and-modules.md), [AI connector](claude/decisions/ai-connector.md), [anomalies and approval](claude/decisions/anomalies-and-approval.md), [languages](claude/decisions/languages.md), [origin of code and libraries](claude/decisions/code-origin-and-licences.md), [way of working](claude/decisions/way-of-working.md)

## Licence

Proprietary, for review only. See [LICENSE](LICENSE). Any other use needs a written agreement.
