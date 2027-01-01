# Software Bill of Materials

Generated on 2027-01-01 by `tools/make_sbom.py`; do not edit by hand. The machine-readable version in the CycloneDX 1.6 format is [sbom.cdx.json](sbom.cdx.json).

The versions are those of the installation in which the tests ran (Python 3.12). Another installation can have other versions within the ranges of `requirements.txt`.

## Own code

| Module | Version | Licence |
|---|---|---|
| `krafikov_account_bill` | 20.0.1.0.0 | Proprietary, see `LICENSE` |
| `krafikov_account_bill_agent` | 20.0.1.0.0 | Proprietary, see `LICENSE` |
| `krafikov_account_bill_agent_nowpayments_link` | 20.0.1.0.0 | Proprietary, see `LICENSE` |
| `krafikov_account_bill_agent_purchase_link` | 20.0.1.0.0 | Proprietary, see `LICENSE` |
| `krafikov_account_bill_check` | 20.0.1.0.0 | Proprietary, see `LICENSE` |
| `krafikov_account_bill_check_purchase_link` | 20.0.1.0.0 | Proprietary, see `LICENSE` |
| `krafikov_account_bill_nowpayments` | 20.0.1.0.0 | Proprietary, see `LICENSE` |
| `krafikov_account_vendor_wallet` | 20.0.1.0.0 | Proprietary, see `LICENSE` |
| `krafikov_ai_model_connector` | 20.0.1.0.0 | Proprietary, see `LICENSE` |
| `krafikov_common` | 20.0.1.0.0 | Proprietary, see `LICENSE` |

No code of others is included. The libraries below are installed separately.

## Libraries added to Odoo

Required directly: `anthropic`, `pypdfium2`. The others are needed by these. `pypdfium2` contains PDFium (BSD-3-Clause and Apache-2.0) with its own components under permissive licences, listed in the `licenses` folder of the package.

| Library | Version | Licence |
|---|---|---|
| `annotated-types` | 0.9.0 | MIT |
| `anthropic` | 2.25.0 | Apache-2.0 |
| `anyio` | 4.17.0 | MIT |
| `docstring-parser` | 0.18.0 | MIT |
| `h11` | 0.16.0 | MIT |
| `httpcore2` | 2.3.0 | BSD-3-Clause |
| `httpx2` | 2.3.0 | BSD-3-Clause |
| `idna` | 3.6 | BSD-3-Clause |
| `jiter` | 0.21.0 | MIT |
| `opentelemetry-api` | 1.46.2 | Apache-2.0 |
| `pydantic` | 2.14.4 | MIT |
| `pydantic-core` | 2.50.5 | MIT |
| `pypdfium2` | 5.16.1 | BSD-3-Clause AND Apache-2.0 |
| `sniffio` | 1.3.1 | MIT OR Apache-2.0 |
| `truststore` | 0.10.5 | MIT |
| `typing-extensions` | 4.16.0 | PSF-2.0 |
| `typing-inspection` | 0.4.5 | MIT |

## Platform

Odoo Community 20.0 (LGPL-3.0), and these libraries of every Odoo installation that our code calls, with what they need. Odoo itself needs more; see its `requirements.txt`.

| Library | Version | Licence |
|---|---|---|
| `certifi` | 2026.11.20 | MPL-2.0 |
| `chardet` | 5.2.0 | LGPL-2.1-or-later |
| `charset-normalizer` | 3.5.3 | MIT |
| `markupsafe` | 2.1.5 | BSD-3-Clause |
| `pillow` | 10.2.0 | HPND |
| `pypdf2` | 2.12.1 | BSD-3-Clause |
| `python-stdnum` | 1.19 | LGPL-2.1-or-later |
| `reportlab` | 4.1.0 | BSD-3-Clause |
| `requests` | 2.31.0 | Apache-2.0 |
| `urllib3` | 2.0.7 | MIT |

The libraries under LGPL are used unmodified and are not distributed with the modules. See [origin of code and libraries](../decisions/code-origin-and-licences.md).

## External services

| Service | When |
|---|---|
| Anthropic API | Only if an administrator selects an external Claude connection and enters a key |
| Any server with the OpenAI-compatible format, including local ones | Only if an administrator enters its address |
| NOWPayments API | Only if the payout module is installed and an administrator tests the connection or switches it to live |
