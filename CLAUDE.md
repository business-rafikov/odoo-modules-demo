# Project

Odoo modules with an AI agent that reads a supplier invoice, drafts the bill, flags anomalies and waits for a person to approve it. An optional module pays bills in stablecoins. Free Community edition, Odoo 20.0 (the most recent stable version as of January 2027).

- Agreed decisions: `claude/decisions/` (start with its `README.md`).
- Plan: `claude/dev/implementation-plan.md`. Progress and next steps: `claude/dev/status.md`.

# Rules

## Way of working

- Perform all work in the `main` branch, in multiple separate commits. Do not create branches or pull requests, even if the session tooling sets one up.
- **Do not run anything on GitHub** (no workflows or Actions). Run all tests and checks here before each push. The only exception is the test with real AI, `.github/workflows/real-ai-test.yml`, which the user starts by hand. Never add another trigger to it.
- Run legal, quality and security checks in a loop: fix what a round finds and repeat, until a complete round finds nothing.
- Save all instructions given by the user in chat to this file.
- Record everything agreed with the user in `claude/decisions/`, and keep `claude/dev/status.md` current.
- The plan was approved and implementation started on 2027-01-01. Follow the phases of the plan; before a larger change of direction, present a plan and wait for approval.

## MUST: origin of code and libraries

- Do not use or copy anybody else's code. Do not copy code from Odoo; build on it only through its public extension points (inheritance, calls).
- Do not use external libraries or code with unknown licensing. Use only external libraries whose licence allows inclusion in a commercial closed-source Odoo module.
- Before adding a library, check its licence and those of everything it depends on, and record it in `claude/decisions/code-origin-and-licences.md`. Run `tools/check_licences.py` and `tools/check_originality.py`.

## Modules

- **Make all modules independent as much as possible.** Each one must install, work and be tested without the others, except for what the list of modules names. What two modules do only together goes into a small connecting module that installs itself. The names of connecting modules end in `_link`. Do not create one where an extendable method in `krafikov_account_bill` is enough.
- General functions that several modules can use, and the general part of anomalies, go into `krafikov_common`, which Odoo installs together with them. Keep it without data, interface and dependencies other than `base`. Shared functions about bills, which need *Invoicing*, go into `krafikov_account_bill`.
- The modules, what each needs and what it is for are listed in `claude/main/architecture.md`. Payouts need no AI and no bill agent, and are installed only on purpose.
- Author prefix: module names start with `krafikov_`, own models with `krafikov.`, and fields, methods and context keys added to Odoo's models with `krafikov_`.
- Everything that only serves demo data is in the folder `demo/` of its module, also Python code. Nothing outside `demo/` and `tests/` may use it.
- Use only features of the Community edition, and check that they exist there. Do not rebuild what Odoo already has built in.
- No bill read by the agent is posted without a person's approval. An approver may override serious (blocking) anomalies, with a written reason.

- Each module has its own settings page:
  - AI connector: model and all limits of AI usage.
  - Vendor wallets: who may verify.
  - Bill checks: which bills are checked, approval, and automatic flags according to the amount and the severity of anomalies.
  - Bill agent: reading by AI.
  - Stablecoin payouts: describes all settings the payment provider needs.

## Stablecoin payouts

- Transfers of stablecoins generally cannot be reversed. Before every payout, check at least: the wallet is new or changed since the last payment; the wallet on the invoice differs from the one saved for the supplier; the bill looks like a duplicate of one already paid.
- Anomalies cover not only bank accounts but also wallet addresses and what belongs to them.
- A payout only knows how many anomalies its bill has, and shows that as a notice that does not block. Details of bill anomalies stay out of the payout module.
- The status of payouts is asked for by a scheduled job. Do not add the webhook of NOWPayments.
- **Do not test with real payments, and never call the real NOWPayments service.** Use the simulation and the local fake server. The documentation must say prominently that no real payments were tested.

## AI

- The connector must allow switching between external paid models and local models. Never switch silently from one to the other.
- All limits of AI usage must be configurable in the user interface of the AI connector module, on its own settings page.
- The connector has budgets of tokens per hour, day and month. Every use of AI must go through it, so that it counts.
- Default model: the basic Haiku model (`claude-haiku-5-5`), for testing.
- The user approved the test with the real Haiku model on 2027-01-01. Real AI is called only by that workflow. Everywhere else, use the scripted provider and simulated servers.
- Supplier invoices (PDF and images) must be supported in English, Portuguese, Russian, Arabic, Amharic, Chinese, Myanmar, Tamil and Vietnamese. Add nothing to the code for other scripts.
- Never put an API key in chat, code, logs or the repository.

## Code and documentation

- Use public official standards for all technologies (Python, JavaScript, XML, PostgreSQL, internal Odoo standards etc). Lint with our own `ruff.toml` and with the configuration of Odoo 20.0, which is used from Odoo's source and never stored here.
- In `ruff.toml`, every item (rules, exceptions, all other settings) has its own line, with an explanatory comment on a separate line above it.
- Proprietary licence: `LICENSE` is the text supplied by the user; do not change it. Do not copy Odoo source code into the modules.
- Build rich documentation in `claude/`, only in standard subfolders and without numeric prefixes in file names:
  - `claude/main/`: all main parts, such as architecture, installation, user guide, security and SBOM.
  - `claude/dev/`: development, testing, plan, status, feasibility.
  - `claude/decisions/`: all decisions.
- When phases 1-7 are complete, create a Software Bill of Materials (SBOM), and keep it current afterwards.
- Keep `README.md` in the root business-oriented, with a full index of the documentation in `claude/`.
- `README.md` presents all modules as a single product in its first part: the title "AI-assisted supplier invoice checking and stablecoin payments for Odoo" (chosen by the user), and one list of problems that covers wrong invoices and irreversible payments. A later part explains that the modules can be installed separately.
- Put every fact into a single place of the documentation and link to it from elsewhere. Show each image only once. Draw diagrams as images (SVG in `claude/main/images/`), not as text. What the AI does and its tools are described in `claude/main/ai.md`.
- `README.md` must highlight the anomaly detection for irreversible stablecoin payments, for a business audience, and the support of PDF and image invoices in the nine languages, and list all supported calendars exactly (Gregorian, Ethiopian, Hijri, Minguo), all in the same style: "Ethiopian" is not set in bold.
- `README.md` must warn that the modules were never tested in real life, that no real payments were tested, and how little was tested with real AI (two runs with Haiku and the same invented documents on 2027-01-01). Change the part about AI only after another test with real AI.
