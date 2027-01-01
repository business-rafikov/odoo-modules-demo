# Development

## Rules

All rules are in [`CLAUDE.md`](../../CLAUDE.md).

## Extension points

| To add | Extend |
|---|---|
| A check | `krafikov.bill.rules._get_checks()`, and the selection `code` of the anomaly |
| A tool of the agent | `krafikov.bill.check._get_tools()` |
| Another reader of documents | `account.move._krafikov_create_check()` with a `proposal`, as in `krafikov_account_bill_agent` |
| Wallets read on the document of a bill | `account.move._krafikov_get_read_wallets()` in `krafikov_account_bill`. All wallets that are read must come from there, so that the payouts compare them |
| Another module that finds anomalies of bills | `account.move._krafikov_count_anomalies()` in `krafikov_account_bill`. Payouts show only these numbers |
| A value that the approval must cover | `account.move._krafikov_get_fingerprint_values()` and the `depends` of `_compute_krafikov_fingerprint` |
| A check before a payout | `krafikov.stablecoin.payout.rules._get_checks()`, and the selection `code` of the payout anomaly |
| A network for wallets | `NETWORKS` in `krafikov_account_vendor_wallet/lib/wallets.py` |
| An AI provider | A subclass of `Provider` in the connector, and the selection `provider` |
| Another use of the connector | `connection._run_agent(...)` or `connection._complete(...)`, with the limits of `company._krafikov_get_ai_limits()`. Pass `company`, and expect `AIBudgetError`, which says when to try again |

The connecting modules for Purchase are good examples.

## Keep the modules independent

- A general function that several modules can use belongs into `krafikov_common/lib/`, and one that needs *Invoicing* into `krafikov_account_bill`. Compare names and numbers only with its `matching.py` ([behaviour](../main/anomalies.md#how-names-and-numbers-are-compared)), and convert dates with `calendars.py`.
- A module may use another one only if its own manifest names it, which `tools/check_dependencies.py` checks. What two modules can only do together belongs into a connecting module with `auto_install`.
- Each module is tested alone, and once together with all others. The tests of a module must not import from modules it does not depend on.
- Before adding a dependency, record the reason in [product and modules](../decisions/product-and-modules.md#independence-of-the-modules).

## Before each commit

```bash
ruff check .
```

```bash
python tools/check_originality.py ODOO_FOLDER
```

```bash
python tools/check_licences.py
```

```bash
python tools/check_dependencies.py
```

After a change of the requirements or a version, also write the [SBOM](../main/sbom.md) again:

```bash
python tools/make_sbom.py ODOO_FOLDER
```

`node tools/make_language_invoices.js FONTS_DIR` draws the sample invoices again after a change of their JSON files.

## Notes on Odoo 20.0

- Access rights are in `ir.access.csv`. The older `ir.model.access.csv` and `ir.rule` no longer exist.
- Uploads need `default_move_type='in_invoice'` in the context; otherwise Odoo creates a journal entry.
- Fill in bills inside `_get_edi_creation()`.
- When scheduled posting fails once, Odoo switches the recurrence of the bill off. That is why unapproved bills are skipped instead.
- `_match_purchase_orders` with `from_ocr=True` replaces the lines of the bill by those of the order, which would hide differences. We use `from_ocr=False`.
- Development used Odoo from source, Python 3.12 and PostgreSQL 16. `python-ldap` and `psycopg2` did not build without system headers; `psycopg2-binary` works and LDAP is not needed.
