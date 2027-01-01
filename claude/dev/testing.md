# Testing

## State

| | |
|---|---|
| Automated tests | 234 in total. Each module passed alone, without the modules it does not need. All except those of the AI connector and the common functions, which know no other module, passed again with everything installed together |
| Removing modules | The agent, the checks and the payouts were each uninstalled while the others stayed. No data or tables were left, and bills kept their approval |
| Real AI | **Never called** |
| Real payments | **Never made, and not planned.** The real NOWPayments service was never called, not even to log in |
| Real company, real invoices | **Never used** |
| Tried by hand in a browser | List, bill, dialog and the settings pages with demo data, a payout in simulation up to the dialog for accepting an anomaly; one upload through the real background job |

The tests replace the AI with prepared answers or with simulated servers on the same computer. They show that the modules handle right, wrong and hostile answers. They do **not** show how well a model reads an invoice.

## Legal, quality and security checks

Done in rounds: after all findings of a round are fixed, everything is checked again, until a complete round finds nothing. A round consists of all tests, the [checks before a commit](development.md#before-each-commit), `ruff` with the configuration of Odoo, `pip-audit` (known vulnerabilities), `bandit` (insecure code), `vulture` (dead code), a search for secrets in the history, and reading the code and documents.

On 2027-01-01, the first round found and fixed: anomalies that stayed a warning when they became serious, changes hidden in the call that posts a bill, two ways around the separate wallet verifier, tokens of unusable AI answers that were not counted, values from a model that the database refuses, copies of a database that kept their AI connection, and dependencies missing in manifests. The second round found nothing. `bandit` still names two harmless lines in the demo data. The libraries that Odoo itself brings are not covered by `pip-audit`; the operator keeps them current together with Odoo. These checks are no independent audit and no legal advice.

## Stablecoin payouts: what this means

The tests use a simulation and a local server that we wrote from the [public reference of NOWPayments](https://documenter.getpostman.com/view/7907941/2s93JusNJt). They show that our side reacts correctly to right, wrong, late and missing answers. They do **not** show that the real service behaves as its reference says. Before any use, the operator must try it with a very small amount and a wallet of their own.

## What the tests cover

| File | Covers |
|---|---|
| connector `test_providers` | Both request formats, errors, limits, scans, scripts with unreliable PDF text |
| connector and agent `test_budget` | Hour, day and month in time zones, waiting and continuing, failed tasks count |
| connector `test_agent`, `test_connection` | Loop, limits, key handling, settings |
| common `test_matching`, `test_calendars`, `test_findings` | When an anomaly counts as the same, names and numbers in many scripts, Ethiopian, Hijri and Minguo dates |
| bills `test_duplicates` | Same number in another spelling, same file, and what is no duplicate |
| wallets `test_wallets` | Checksums with published examples, who can verify |
| checks `test_rules` | Every check, triggered and not triggered |
| checks `test_approval` | Every way to post, forged approvals, changes after approval, recurring bills |
| checks `test_scope` | Checks without any agent: on request, for all new bills |
| checks `test_flags`, `test_wallets`, `test_access` | Rules for flags, wallets on invoices, rights, portal, other companies |
| checks `test_tour` | In a browser: accept, approve, post |
| agent `test_intake` | Upload, email, images, credit notes, electronic invoices, reading again |
| agent `test_agent`, `test_access` | Invented IDs, wrong tool calls, hidden instructions, retries, interruptions, other companies |
| agent `test_real_ai` | The measurement for phase 8, here with scripted answers |
| agent `test_languages`, `test_lib` | Nine languages, answers of the AI that do not fit |
| payouts `test_client` | Requests to NOWPayments, certain and uncertain failures, no secrets in messages |
| payouts `test_checks`, `test_read_wallets` | Every check before a payout, triggered and not triggered |
| payouts `test_flow`, `test_views` | Rights, limits, lost answers, wrong codes, changed answers, payment of the bill, settings |
| connecting modules | Links to orders and all differences |

## Run them

```bash
odoo-bin -d test --addons-path odoo/addons,odoo-modules-demo -i krafikov_account_bill_agent --with-demo \
  --test-tags /krafikov_ai_model_connector,/krafikov_account_bill_agent --stop-after-init
```

Every module has a tag with its own name. To test the connecting modules, install both sides, for example `krafikov_account_bill_agent,purchase`. The browser test needs Chrome or Chromium, and is skipped without it. All these tests run on the development machine. Only the [test with real AI](#phase-8-test-with-real-ai) runs on GitHub.

## Phase 8: test with real AI

The owner approved this test on 2027-01-01. It runs on GitHub, because the key can be stored safely there.

| | |
|---|---|
| Workflow | `.github/workflows/real-ai-test.yml`, *Test with real AI*. Starts only by hand, and uses no actions of other authors |
| Test | `krafikov_account_bill_agent/tests/test_real_ai.py`, tag `krafikov_real_ai`. Never part of the normal tests |
| Model | Claude Haiku 5.5 |
| Documents | The nine sample invoices, each as PDF and as image, and five difficult ones: wrong total, changed bank account, changed wallet, credit note, hidden instruction |
| Measured | Each field: right, uncertain (wrong, but the AI said so) or wrong. Also anomalies, tokens and time |
| The run fails if | a document is not read, an expected anomaly is missing, a wallet address is copied wrongly, or a bill is posted. Other reading errors are only measured |
| Limit | No new document is started after 3,000,000 tokens |

To run it:

1. Create an API key in the Claude Console, with a low spending limit.
2. In the repository on GitHub, open *Settings > Secrets and variables > Actions > New repository secret*. Name: `ANTHROPIC_API_KEY`. The key never goes into chat or a file.
3. Open *Actions > Test with real AI > Run workflow*. The result is in the summary of the run.
4. Delete the secret and the key afterwards, if they are no longer needed.

The results then go into this page, and the warning in `README.md` is updated to say what was tested. Amharic, Myanmar and Tamil deserve the closest look: models generally have less practice with them.
