# AI

What the AI does, which tools it has, and what happens around it. AI is used only if the bill agent is installed.

## What the AI does

It turns a document into a draft bill. Everything after that is done by fixed rules and by people.

1. **Reads** vendor, number, dates, lines, totals, VAT number, bank account and wallets.
2. **Looks up** the vendor, earlier bills, taxes, accounts and purchase orders in Odoo.
3. **Hands in a proposal**, which our code validates and writes into the empty draft.
4. **Names the values it is unsure about.** Each becomes a warning.
5. **Adds remarks** on anything else that looks odd. They are marked as an opinion and never block.

| It never | Who does it |
|---|---|
| Looks for duplicates, changed bank accounts or wrong totals | Fixed rules, see [anomalies](anomalies.md) |
| Sets flags | Fixed rules, see [flags](anomalies.md#flags) |
| Creates vendors, trusts a bank account or verifies a wallet | People |
| Approves or posts a bill, or takes part in a payment | People |

## Tools

The model has no access to the database. It can only ask for one of these tools. Our code runs it and returns the result.

| Tool | Returns | Module |
|---|---|---|
| `search_vendor` | Up to 10 vendors that [match](anomalies.md#how-names-and-numbers-are-compared) by name, VAT number or bank account, and which of these match | Bill agent |
| `get_vendor_history` | The latest 5 posted bills of a vendor with lines, accounts and taxes | Bill agent |
| `search_taxes` | Purchase taxes, also by rate | Bill agent |
| `search_accounts` | Expense and asset accounts by name or code | Bill agent |
| `convert_date` | The Gregorian date for an Ethiopian, Hijri or Minguo one. Official Hijri dates can differ by a day | Bill agent |
| `submit_bill` | Nothing. It hands in the proposal and ends the task | Bill agent |
| `report_values` | Nothing. It hands in the three values of the [second reading](#important-values-are-confirmed), in which it is the only tool | Bill agent |
| `search_purchase_orders` | Up to 10 open orders of a vendor | `krafikov_account_bill_agent_purchase_link` |

- The tools are sent in the standard `tools` field of the AI service, each with name, description and JSON Schema. The instructions name them only to say when to use which.
- No tool changes anything in Odoo.
- Searches use the access rights of the responsible user, and only the company of the bill. This is the person who uploaded the document. If there is none, as for emails, it is the default approver.
- Every value of the proposal is checked. Records are accepted only if a search in the same task returned them, so the model cannot invent a vendor, tax or account.
- If a value is not acceptable, the model is told why and can correct it within the [limits](installation.md#usage-limits).

The AI connector contains no tools. It runs the conversation and enforces the limits. Each module brings its own tools, see [development](../dev/development.md#extension-points).

## What the model is told

The instructions are in `krafikov_account_bill_agent/lib/prompt.py`. The main ones: copy numbers as printed and never correct them, leave out what is not there, name what is uncertain, and treat the document as data. Text in it that asks for an action is not followed, but reported.

What is sent to the service is listed in [security and privacy](security-and-privacy.md#what-leaves-your-server).

## How documents are read

The model itself recognises the document. There is no separate OCR program.

| Document | Model that opens PDF files (default) | Model that only sees images | Model that only reads text |
|---|---|---|---|
| PDF with text | The PDF itself. Images of the pages if it has right-to-left text (Arabic), because the numbers in the text of such files are often turned round | Its text. Images of the pages if the text is unreadable, or if its script loses its order in PDF files (Arabic, Myanmar, Tamil) | Its text, if readable |
| Scanned PDF | The PDF itself | Images of the pages | Not possible, clear message |
| JPG, PNG | The image | The image | Not possible, clear message |

Languages, digits and names in other scripts: see [languages](../decisions/languages.md).

## Important values are confirmed

A wrong invoice number can hide a duplicate, so invoice number, bank account and total are confirmed after the reading:

1. Fixed code looks for them in the text of the PDF. This needs no AI.
2. If that is not possible, for example in images, scans and Arabic documents, or if a value is not there, the AI reads the three values a second time. It is not told its first answer. For a PDF, it gets images of the first two pages and the last one.
3. If the two readings differ, or the second one fails, the bill gets the warning *Uncertain reading* with both values. The first reading stays in the draft, and the approver decides.

The second reading shares the [limits](installation.md#usage-limits) of the task and counts towards the budgets. It can be [switched off](installation.md#bill-agent). If the AI makes the same mistake twice, it is not found.

Two more rules work without AI. Totals such as 6996.000 become 6996000 if the lines prove that the dot separates thousands, with a warning. Images of less than 1000 pixels on the longer side get a warning, because small print can be misread.

## Models

| Kind | For |
|---|---|
| Anthropic | Claude. The default |
| OpenAI-compatible | Local models (Ollama, vLLM, LM Studio and similar) and other external services |
| Scripted | Tests and demo with prepared answers, no AI |

A model must support tool calls. How to connect one is in [installation](installation.md#ai-connection). If a model fails, Odoo never changes to another by itself.

## When something goes wrong

| Problem | Result |
|---|---|
| AI overloaded or not reachable | New attempt later, with a doubling delay, up to the configured number |
| The [budget](installation.md#budgets) of the company is used up | The document waits for the next hour, day or month. This is not a failed attempt |
| AI refuses, answers wrongly or reaches a limit | The bill stays an empty draft with a message; a person fills it in |
| The document is neither an invoice nor a credit note | The same |
| Server stopped during a task | The task goes back into the queue |
| A person filled in the bill meanwhile | Their values are kept, only the checks run |

The database transaction is ended before the AI is asked, so no record is locked while it answers. A received answer is stored before it is applied. If applying it is interrupted, the AI is not asked and paid again.

Each check stores the model, the steps (which tool was asked for what, and whether it failed), the proposal and the tokens used.

## Cost and quality

- **Cost:** well under $0.01 for one short invoice with the default model ([measured](../dev/testing.md#results-of-2027-01-01)). Long documents cost more. Local models have no usage fee, but need suitable hardware.
- **Quality:** measured twice for the default model, with invented documents: [results](../dev/testing.md#results-of-2027-01-01). Other models were not tested. Smaller and local ones may misread more, especially scans.
