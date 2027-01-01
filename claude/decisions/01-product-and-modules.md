# Decisions: product and modules

| Decision | Source | Reason |
|---|---|---|
| Latest stable Odoo, 20.0, free Community edition | owner | |
| Three modules: `ai_model_connector`, `account_bill_agent`, `account_bill_agent_purchase` | owner | The connector is reusable; customers without Purchase are not forced to install it |
| The purchase add-on installs automatically when Purchase is present. It reports differences and reuses Odoo's own order linking | plan | |
| Proprietary licence | owner | |
| Business-oriented `README.md` with an index of `/claude` and a warning that nothing was tested in real life or with real AI | owner | |
| Public official standards for every technology used | owner | Listed in the [plan](../02-implementation-plan.md#standards) |
