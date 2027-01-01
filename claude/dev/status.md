# Status

Last updated: 2027-01-01. This page lets a new session continue without the earlier chat. What was agreed is in [decisions](../decisions/README.md).

| Phase | State |
|---|---|
| 1-6: modules, approval, intake, connector, checks, interface | Done |
| 7: documentation, README, SBOM | Done |
| Stablecoin payouts, wallet anomalies, flags and settings pages (added on 2027-01-01) | Done, **without any real payment** |
| Independent modules: checks without AI, payouts without the agent (2027-01-01) | Done |
| 8: test with real AI | **Waits for the owner** |

## Waiting for the owner

1. Approval of phases 1-7 and of the additions.
2. Then an Anthropic API key, entered through the secure form, never in chat or in the repository.

Real AI has not been called. See [testing](testing.md) for what was and was not tested.

## Known limits

- No monthly token budget; only limits per document.
- Hand-entered bills are checked only on request, unless switched on. Bank payments are not checked.
- Without the bill agent, nothing is read from the document, so printed totals and VAT numbers are not compared.
- Payouts: one bill each; network fees are booked by hand; only the networks listed in the [installation](../main/installation.md#stablecoin-payouts) have coins ready; QR codes are not read.
- Official Hijri dates can differ by one day from the calculation.
- The interface is in English only. Invoices can be in any language.
