# Decisions: origin of code and libraries

| Decision | Source |
|---|---|
| Nobody else's code is used or copied, including Odoo's. We build on Odoo through inheritance and calls | owner, MUST |
| No library or code with an unknown licence | owner, MUST |
| Only libraries whose licence allows inclusion in a commercial closed-source Odoo module | owner, MUST |
| A Software Bill of Materials is created when phases 1-7 are complete | owner |
| Two scripts check this before a commit: `tools/check_licences.py` and `tools/check_originality.py` | developer |

## Libraries we add to Odoo

| Library | Licence | Used for |
|---|---|---|
| `anthropic` | Apache-2.0 | External Claude models |
| `pypdfium2`, contains PDFium | BSD-3-Clause, Apache-2.0 | Drawing PDF pages for models that cannot open PDF files |

Everything they depend on is MIT, BSD, Apache-2.0 or PSF. Checked on 2027-01-01. The libraries are installed separately and are not stored in this repository.

## Libraries that are part of every Odoo installation

Our code also calls some of these. They are listed with their licences in the [SBOM](../main/sbom.md#platform). The LGPL allows closed-source software to use an unmodified, separately installed library. Odoo itself is used on the same terms (LGPL-3.0).

## Images and names

- Icons and diagrams were drawn for this project. Screenshots show Odoo with our modules and invented data.
- Names of other companies and products are used only to say what the modules work with.

## Development only

- Sample invoices in `krafikov_account_bill_agent/tests/invoices` are our own, with invented companies. They were drawn with Noto fonts under the SIL Open Font License, which allows embedding in documents. The font files are not stored here.
- `freezegun` (Apache-2.0) sets the clock in tests. Odoo brings it for its own tests.
- `ruff` (MIT) and Playwright (Apache-2.0) are tools and not part of the product.
- The first version of `ruff.toml` was a copy of Odoo's file (LGPL-3.0). It was replaced with our own on 2027-01-01. The copy remains in the older git history.
