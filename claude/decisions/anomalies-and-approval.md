# Decisions: anomalies and approval

| Decision | Source | Reason |
|---|---|---|
| No bill read by the agent is posted without a person's approval | owner | |
| An approver may override a serious (blocking) anomaly with a written reason | owner | |
| Anomalies are separate database records linked to a bill, shown mainly on the bill | plan | |
| Anomaly logic stays in the main module; it is extracted only if another module needs it | plan | |
| An approval covers exactly what was seen; any change cancels it | plan | |
| The same number or the same file blocks; only the same date and amount with another number warns | developer | A supplier may send two equal deliveries on one day |
| A vendor without any verified bank account gives a warning, not a block | developer | Otherwise every new vendor would need an override |
| Unapproved bills are skipped by scheduled posting | developer | Odoo would switch off their recurrence after one failure |
| A copy of a covered bill, such as the next recurring one, needs its own approval | developer | |
