# Decisions: anomalies and approval

| Decision | Source | Reason |
|---|---|---|
| No bill read by the agent is posted without a person's approval | owner | |
| An approver may override a serious (blocking) anomaly with a written reason | owner | |
| Anomalies are separate database records linked to a bill, shown mainly on the bill | plan | |
| An approval covers exactly what was seen; any change cancels it | plan | |
| Bills are flagged automatically according to the amount and the severity of anomalies, with rules on the settings page of the bill checks | owner | |
| Checks, flags and approval work without AI, in a module of their own | owner (independent modules) | They are plain calculations |
| Names and numbers are [compared](../main/anomalies.md#how-names-and-numbers-are-compared) by fixed code, not by the AI | developer | The same values always give the same result, while a model can overlook one digit. The AI does not check its own work. The list of vendors stays in Odoo, and no tokens are spent |
| Without the agent, a person asks for a check with a button. All new bills, or imported electronic invoices, can be checked automatically | developer | Installing a module must not suddenly stop people from posting bills |
| "Amount" covers both meanings: the number of anomalies and the amount of the bill. Each rule can be switched off | developer | The instruction can be read both ways |
| A flag (yellow, red) shows what to look at first. It never changes what blocks an approval | developer | Otherwise a change of a setting could weaken the approval |
| Anomalies also cover wallet addresses on invoices | owner | Needed for [stablecoin payouts](stablecoin-payouts.md) |
| Any wallet on an invoice that is not the verified one blocks the bill. Without any known wallet or bank account it is a warning | developer | Same rule as for bank accounts |
| The same number or the same file blocks; only the same date and amount with another number warns | developer | A supplier may send two equal deliveries on one day |
| A vendor without any verified bank account gives a warning, not a block | developer | Otherwise every new vendor would need an override |
| Unapproved bills are skipped by scheduled posting | developer | Odoo would switch off their recurrence after one failure |
| A copy of a covered bill, such as the next recurring one, needs its own approval | developer | |
