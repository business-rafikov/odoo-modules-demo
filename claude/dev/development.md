# Development

## Rules

`CLAUDE.md` in the root holds all rules. The most important ones: own code only, libraries only with a licence that fits closed-source software, the `krafikov_` prefix, work in `main`, no real AI before the owner's approval, no real payments.

## Extension points

| To add | Extend |
|---|---|
| A check | `krafikov.bill.agent.rules._get_checks()`, and the selection `code` of the anomaly |
| A tool of the agent | `krafikov.bill.agent.run._get_tools()` |
| A value that the approval must cover | `account.move._krafikov_get_fingerprint_values()` and the `depends` of `_compute_krafikov_fingerprint` |
| A check before a payout | `krafikov.stablecoin.payout.rules._get_checks()`, and the selection `code` of the payout anomaly |
| A network for wallets | `NETWORKS` in `krafikov_account_bill_agent/lib/wallets.py` |
| An AI provider | A subclass of `Provider` in the connector, and the selection `provider` |
| Another use of the connector | `connection._run_agent(...)` or `connection._complete(...)`, with the limits of `company._krafikov_get_ai_limits()` |

The purchase add-on uses the first three and is a good example.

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
