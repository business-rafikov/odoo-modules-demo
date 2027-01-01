# Decisions: anomalies and approval

| Decision | Source | Reason |
|---|---|---|
| No bill read by the agent is posted without a person's approval | owner | |
| An approver may override a serious (blocking) anomaly with a written reason | owner | |
| Anomalies are separate database records linked to a bill, shown mainly on the bill | plan | |
| Anomaly logic stays in the main module; it is extracted only if another module needs it | plan | |
| An approval covers exactly what was seen; any change cancels it | plan | |
