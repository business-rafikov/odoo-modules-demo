# Decisions: product and modules

| Decision | Source | Reason |
|---|---|---|
| Latest stable Odoo, 20.0, free Community edition | owner | |
| Three modules: `krafikov_ai_model_connector`, `krafikov_account_bill_agent`, `krafikov_account_bill_agent_purchase` | owner | The connector is reusable; customers without Purchase are not forced to install it |
| Author prefix `krafikov_` for modules, `krafikov.` for own models, `krafikov_` for fields added to Odoo's models | owner for modules, developer for the rest | Odoo identifies a module only by its folder name, and models and fields only by theirs. Two providers using the same name would clash |
| Fourth module: `krafikov_account_bill_agent_nowpayments`, [stablecoin payouts](stablecoin-payouts.md). It is never installed automatically | owner for the module, developer for the rest | Nobody should get a payment function without asking for it |
| Each module with settings has its own settings page: AI connector, bill agent, stablecoin payouts | owner | |
| The purchase add-on installs automatically when Purchase is present. It reports differences and reuses Odoo's own order linking | plan | |
| Proprietary licence, with the text supplied by the owner in `LICENSE`; manifests say `Other proprietary` | owner | Compatible with Odoo Community, see below |
| Business-oriented `README.md` with an index of `/claude` and a warning that nothing was tested in real life or with real AI | owner | |
| Public official standards for every technology used | owner | Listed in the [plan](../dev/implementation-plan.md#standards) |

## Licence and Odoo

Checked on 2027-01-01. This is a technical reading, not legal advice.

- Odoo Community is published under LGPL-3.0. Modules that only build on it may have their own licence. They must not contain copied Odoo code, and must not limit the rights that the LGPL gives for Odoo itself. Section 5 of the licence states the latter.
- `Other proprietary` is a licence value that Odoo 20.0 accepts in a manifest.
- The licence permits review only. A customer who uses the modules needs a separate written agreement (section 4).
- The licence names "the publisher" and no person.
- Code origin and the licences of libraries: [separate page](code-origin-and-licences.md).
