# Decisions: product and modules

| Decision | Source | Reason |
|---|---|---|
| Latest stable Odoo, 20.0, free Community edition | owner | |
| Three modules: `krafikov_ai_model_connector`, `krafikov_account_bill_agent`, `krafikov_account_bill_agent_purchase` | owner | The connector is reusable; customers without Purchase are not forced to install it |
| Author prefix `krafikov_` for modules, `krafikov.` for own models, `krafikov_` for fields added to Odoo's models | owner for modules, developer for the rest | Odoo identifies a module only by its folder name, and models and fields only by theirs. Two providers using the same name would clash |
| The purchase add-on installs automatically when Purchase is present. It reports differences and reuses Odoo's own order linking | plan | |
| Proprietary licence | owner | |
| Business-oriented `README.md` with an index of `/claude` and a warning that nothing was tested in real life or with real AI | owner | |
| Public official standards for every technology used | owner | Listed in the [plan](../02-implementation-plan.md#standards) |
