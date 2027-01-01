# 1. Feasibility and market check

Checked on 2027-01-01 against Odoo Community `20.0`, commit `170e4dae`.

**Conclusion: build it, for Odoo 20.0 Community.** Community has every extension point we need. Odoo's own bill digitization is not in Community. Reading invoices with AI is already a crowded market, so the value of this module has to come from the anomaly checks and an approval step that cannot be bypassed.

## Does Community support what we need?

| Need | In Community 20.0? | Evidence |
|---|---|---|
| Vendor bills, taxes, journals | Yes | `account`, LGPL-3 |
| Upload or email a PDF into a draft bill | Yes, but the bill stays **empty** | Tested: no vendor, no lines |
| Plug in our own document reader | Yes | `account.move._get_edi_decoder()`; tested with a custom reader |
| Real e-invoices keep priority over AI | Yes | Readers are ranked by `priority`; XML inside a PDF is unpacked first |
| Background processing | Yes | `ir.cron._trigger()` and `_commit_progress()`; no extra queue module |
| Duplicate detection | Yes | `duplicated_ref_ids`; tested |
| Unusual amount or date detection | Partly | Needs at least 10 earlier posted bills from the vendor; a 1000x amount raised no warning with less history |
| Purchase orders to compare against | Partly | `purchase` already links bills to purchase orders; 3-way matching (`account_3way_match`) is an upgrade that is absent from Community |
| Human approval before posting | **No** | Must be built; `review_state` is reviewed *after* posting |
| AI framework | **No** | No AI or extraction module in the 20.0 source; must be built |
| Claude SDK next to Odoo's dependencies | Yes | `anthropic` 2.25.0 on Python 3.12; `pip check` is clean. It installs a newer `idna` than Odoo pins (3.22 against 3.6) |

The test environment left out `python-ldap` and used `psycopg2-binary`. Neither affects this module.

### Findings that shape the design

1. **Odoo can post a machine-filled bill by itself.** With a vendor set to auto-post, a bill filled by our test reader was posted at once with no person involved. The approval check therefore has to sit in the model (`_post()`, plus direct writes of `state`), and not only on a button.
2. **Odoo does not stop a bill that carries an untrusted vendor bank account.** It posted in our test without a warning. A changed bank account is a common sign of payment fraud, so we need our own check.
3. **Security files changed in 20.0.** `ir.model.access.csv` and `ir.rule` are replaced by one `ir.access` model and `ir.access.csv`. Examples written for 19.0 or earlier do not apply.
4. **The upload must set the document type.** Without `default_move_type='in_invoice'` Odoo creates a plain journal entry and not a bill.

## Does Odoo already have this?

| Option | Edition and cost | Reads the PDF | Explains anomalies | Enforced approval |
|---|---|---|---|---|
| Odoo Document Digitization | Needs `account_extract`, which is absent from Community and marked as an upgrade in its settings; uses prepaid credits | Yes | Not found | Not found |
| Odoo Community on its own | Free | No | Duplicates, plus unusual amounts after 10 bills | No |
| Third-party apps, several for 20.0 | Mostly paid and proprietary | Yes | Duplicate blocking in at least one | Some keep bills in draft |
| **This module** | Proprietary licence; AI usage is paid, or free of usage fees with a local model | Yes | **Yes, with evidence** | **Yes** |

The third-party row comes from app store search results, not from testing those apps.

## Are there free AI connectors we could reuse?

Yes, but none was confirmed to fit: Odoo 20.0 Community, Claude and local models, and a licence that works with a proprietary product.

| Connector | 20.0 Community | Claude and local models | Licence | Problem |
|---|---|---|---|---|
| [OCA `ai_connection`](https://github.com/OCA/ai) | No, the 20.0 branch has no modules | OpenAI connector only | AGPL-3 | Licence conflicts with a proprietary product |
| [Apexive `llm`](https://github.com/apexive/odoo-llm) | No, full set on 18.0, three modules on 19.0 | Yes | LGPL-3 | Must be ported; about 2,800 lines, built around chat |
| [`ci_ai`](https://apps.odoo.com/apps/modules/20.0/ci_ai) | Requires Enterprise | Yes | LGPL-3 | Not for Community |
| [`much_bring_your_own_ai`](https://apps.odoo.com/apps/modules/20.0/much_bring_your_own_ai) | Requires Enterprise | Yes | OPL-1 | Not for Community |
| [`socratesapps_ai_base`](https://apps.odoo.com/apps/modules/20.0/socratesapps_ai_base) | Yes, per listing | Local models not confirmed | LGPL-3, per listing | Price, quality and code not confirmed |

The first two were checked in their source code on 2027-01-01, the others only through search results. **Decision:** write a small connector of our own, as a separate module so that it can be replaced later.

## Is it useful for a business?

Yes, for companies that still receive PDF or scanned bills and run Community.

- **Cost:** published benchmarks put the average at about $9-11 per invoice, against under $3 for the best performers. Definitions differ between sources.
- **Exceptions:** about one invoice in five needs manual handling, according to a secondary summary of Ardent Partners' 2026 figures.
- **Fraud:** the 2025 AFP survey reports vendor impostor fraud at 45% of organizations, up from 34%.

**The main argument against it:** structured e-invoicing is becoming mandatory. Belgium started in January 2026, and Poland and France are phasing it in. Domestic PDF bills will decline there. Foreign suppliers and countries without a mandate remain, and the checks and approval are just as useful for e-invoices. The plan therefore lets them run on imported e-invoices too, without AI cost.

## Not verified

- `odoo.com` cannot be reached from the build environment. Edition and pricing statements rely on the source code and on search summaries.
- No live AI call was made, because no API key is available. Reading accuracy is unproven until the final, postponed evaluation step.

## Sources

- [Odoo source, branch 20.0](https://github.com/odoo/odoo/tree/20.0)
- [Odoo 20.0: Document digitization](https://www.odoo.com/documentation/20.0/applications/finance/accounting/vendor_bills/invoice_digitization.html) and [edition comparison](https://www.odoo.com/page/editions)
- App store examples: [doccraft_ai](https://apps.odoo.com/apps/modules/20.0/doccraft_ai/), [ai_vendor_bill_ocr](https://apps.odoo.com/apps/modules/18.0/ai_vendor_bill_ocr), [account_invoice_import_llm](https://apps.odoo.com/apps/modules/18.0/account_invoice_import_llm)
- Cost and exceptions: [Tipalti](https://tipalti.com/resources/learn/cost-per-invoice/), [Tailride](https://tailride.so/blog/invoice-management-statistics-2026)
- Fraud: [AFP 2025 survey highlights](https://truist.com/content/dam/truist-bank/us/en/documents/info/cci/2025-afp-payments-fraud-control-survey-report-key-highlights.pdf)
- E-invoicing: [Deloitte on Belgium](https://www.deloitte.com/be/en/services/tax/blogs/tax-legal-pulse/e-invoicing-real-time-compliance-eu-level-turning-legal-obligations-strategic-wins.html), [fiskaly on Europe](https://www.fiskaly.com/blog/e-invoicing-mandates-in-europe-2026)
