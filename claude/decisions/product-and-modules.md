# Decisions: product and modules

| Decision | Source | Reason |
|---|---|---|
| Latest stable Odoo, 20.0, free Community edition | owner | |
| **All modules are as independent as possible** | owner | Each can be used alone. See [below](#independence-of-the-modules) |
| Author prefix `krafikov_` for modules, `krafikov.` for own models, `krafikov_` for fields added to Odoo's models | owner for modules, developer for the rest | Odoo identifies a module only by its folder name, and models and fields only by theirs. Two providers using the same name would clash |
| The module for [stablecoin payouts](stablecoin-payouts.md) is never installed automatically | developer | Nobody should get a payment function without asking for it |
| Each module with settings has its own settings page: AI connector, vendor wallets, bill checks, bill agent, stablecoin payouts | owner | |
| The comparison with purchase orders installs itself when Purchase is present. It reports differences and reuses Odoo's own order linking | plan | |
| Proprietary licence, with the text supplied by the owner in `LICENSE`; manifests say `Other proprietary` | owner | Compatible with Odoo Community, see below |
| Business-oriented `README.md` with an index of `/claude` and a warning about what was not tested in real life, with real AI and with real payments | owner | |
| The first part of `README.md` presents all modules as a single product, with one list of problems from wrong invoices and irreversible payments. A later part explains the separate installation | owner | |
| Each image is shown only once in the documentation | owner | |
| Everything for demo data is in the folder `demo/` of its module | owner | Separate from the code that customers use |
| Public official standards for every technology used | owner | Listed in the [plan](../dev/implementation-plan.md#standards) |

## Independence of the modules

Decided on 2027-01-01. Before, everything depended on the bill agent, also the payouts.

| Dependency that remains | Why |
|---|---|
| All modules except the AI connector need *Invoicing* of Odoo | They work on vendor bills |
| All modules for vendor bills need `krafikov_common`, directly or through the vendor wallets | General functions stand in one place instead of several copies (owner). It has no data and needs nothing but Odoo |
| Bill checks and payouts need the vendor wallets | One register of verified wallets. Two registers could contradict each other, which is exactly what the checks look for |
| Bill checks and payouts need `krafikov_account_bill` | Both look for duplicates in the same way |
| The bill agent needs the AI connector | It cannot read without a model |
| The bill agent needs the bill checks | No bill read by AI is posted without the approval of a person |

Other choices:

- What two modules can only do together is in a connecting module, which installs itself when both are there and disappears with either of them.
- A function that several modules can use goes into `krafikov_common`. What belongs to one subject, such as the formats of wallet addresses, stays in the module of that subject.
- The general part of anomalies is in `krafikov_common` too (owner). It was in the vendor wallets, which find no anomalies. Shared functions about bills, such as the search for duplicates, are in `krafikov_account_bill` (owner), because they need *Invoicing* and have nothing to do with wallets.
- The payout module was renamed to `krafikov_account_bill_nowpayments`.
- The names of connecting modules end in `_link` (owner). It means: installs itself, nothing to do.
- A connecting module is only for code that needs both sides, such as Odoo's Purchase app. Where one module only needs to ask another something, `krafikov_account_bill` has a method with an empty answer, and the module that knows the answer extends it. That replaced the connecting module of agent and payouts (owner).
- The right to verify wallets is separate (*Wallet Verifier*). Bill approvers and payout approvers have it too.
- By default, the person who entered or last changed a wallet cannot verify it. This is a setting of the vendor wallets.

## Licence and Odoo

Checked on 2027-01-01. This is a technical reading, not legal advice.

- Odoo Community is published under LGPL-3.0. Modules that only build on it may have their own licence. They must not contain copied Odoo code, and must not limit the rights that the LGPL gives for Odoo itself. Section 5 of the licence states the latter.
- `Other proprietary` is a licence value that Odoo 20.0 accepts in a manifest.
- The licence permits review only. A customer who uses the modules needs a separate written agreement (section 4).
- The licence names "the publisher" and no person.
- Code origin and the licences of libraries: [separate page](code-origin-and-licences.md).
