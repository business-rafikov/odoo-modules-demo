# Testing

## State on 2027-01-01

| | |
|---|---|
| Automated tests | 124 for the connector and the bill agent, 99 for the bill agent together with Purchase, 52 for stablecoin payouts. All passed |
| Real AI | **Never called** |
| Real payments | **Never made, and not planned.** The real NOWPayments service was never called, not even to log in |
| Real company, real invoices | **Never used** |
| Tried by hand in a browser | List, bill, dialog and the settings pages with demo data, a payout in simulation up to the dialog for accepting an anomaly; one upload through the real background job |

The tests replace the AI with prepared answers or with simulated servers on the same computer. They show that the modules handle right, wrong and hostile answers. They do **not** show how well a model reads an invoice.

## Stablecoin payouts: what this means

The tests use a simulation and a local server that we wrote from the [public reference of NOWPayments](https://documenter.getpostman.com/view/7907941/2s93JusNJt). They show that our side reacts correctly to right, wrong, late and missing answers. They do **not** show that the real service behaves as its reference says. Before any use, the operator must try it with a very small amount and a wallet of their own.

## What the tests cover

| File | Covers |
|---|---|
| connector `test_providers` | Both request formats, errors, limits, scans, scripts with unreliable PDF text |
| connector `test_agent`, `test_connection` | Loop, limits, key handling, settings |
| `test_intake` | Upload, email, images, credit notes, electronic invoices, reading again |
| `test_agent` | Invented IDs, wrong tool calls, hidden instructions, retries, interruptions, other companies |
| `test_rules` | Every check, triggered and not triggered |
| `test_approval` | Every way to post, forged approvals, changes after approval, recurring bills |
| `test_access` | Rights, portal, other companies |
| `test_languages`, `test_lib` | Nine languages, names, digits, calendars |
| `test_tour` | In a browser: accept, approve, post |
| `test_wallets` | Checksums with published examples, register of wallets, wallets on invoices |
| `test_flags` | Every rule for flags |
| `test_client` | Requests to NOWPayments, certain and uncertain failures, no secrets in messages |
| `test_checks` | Every check before a payout, triggered and not triggered |
| `test_flow`, `test_views` | Rights, limits, lost answers, wrong codes, changed answers, payment of the bill, settings |
| `test_purchase` | Links to orders and all differences |

## Run them

```bash
odoo-bin -d test --addons-path odoo/addons,odoo-modules-demo -i krafikov_account_bill_agent --with-demo \
  --test-tags /krafikov_ai_model_connector,/krafikov_account_bill_agent --stop-after-init
```

Add `purchase` to `-i` and `/krafikov_account_bill_agent_purchase` to the tags for the add-on. For payouts, install `krafikov_account_bill_agent_nowpayments` with the tag of the same name. The browser test needs Chrome or Chromium, and is skipped without it. GitHub runs everything on each push (`.github/workflows/tests.yml`).

## Phase 8: test with real AI

Only after the owner has approved phases 1-7.

1. The owner enters an API key through the secure form.
2. Claude Haiku 5.5 reads the nine sample invoices in `krafikov_account_bill_agent/tests/invoices`, each as PDF and as image, and some difficult ones: wrong total, changed bank account, credit note, hidden instruction.
3. Measured per field and language: right, wrong, marked as uncertain. Also tokens, cost and time.
4. The results go into this page, and the warning in `README.md` is updated to say what was tested.

Amharic, Myanmar and Tamil deserve the closest look: models generally have less practice with them.
