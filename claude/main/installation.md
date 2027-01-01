# Installation and configuration

> The modules were never tested in real life, and no testing with real AI was performed. Use a test database.

## Requirements

- Odoo 20.0 Community with a chart of accounts, Python 3.12 or newer, PostgreSQL 16 or newer.
- A server on which Python packages can be installed. Odoo Online does not allow this.
- At least one background worker (`--max-cron-threads` of 1 or more, which is the default).
- With several workers, `--limit-time-real-cron` must be higher than the time limit of one task (100 seconds by default).

## Installation

1. Install the two libraries in the Python environment of Odoo:

   ```bash
   pip install -r requirements.txt
   ```

2. Add this repository to the `addons_path` of Odoo and restart it.
3. In *Apps*, choose *Update Apps List* and install **Krafikov Bill Agent**. Odoo adds the connector, and the purchase add-on if Purchase is installed.

A database with demo data shows three ready examples, which need no AI.

## AI connection

*Settings > AI Connector*. Only administrators can open it.

| To use | Do this |
|---|---|
| Claude (default: Claude Haiku 5.5) | Open the connection and enter the API key. Or leave the field empty and set the environment variable named in *API Key Variable* on the server |
| A local model (Ollama, vLLM, LM Studio) | *Manage AI connections*, new connection, provider *OpenAI-compatible*, address such as `http://localhost:11434/v1`, name of the model. Switch off *Reads PDF* or *Reads Images* if the model cannot do it. Tool calls are required |
| The demo without AI | Select the scripted connection |

Then select the connection on the settings page. Each company can have its own. Odoo never changes to another connection by itself.

## Usage limits

All on *Settings > AI Connector*:

| Limit | Default | Applies to |
|---|---|---|
| Answers, tokens, time of one task | 12 / 200,000 / 100 s | One document |
| Attempts and first delay after temporary failures | 3 / 5 min | One document |
| File size and PDF pages | 15 MB / 50 | One document |
| Output tokens and waiting time | 16,000 / 60 s | One answer of the connection |

There is no monthly budget. Set a spending limit at the AI provider. *Vendors > Bill Agent Runs* shows the tokens of every document and their sum.

## Bill agent

*Settings > Invoicing > Vendor Bills*, per company:

| Setting | Default | Meaning |
|---|---|---|
| Bill Agent | on | Read uploaded and emailed documents |
| Default approver | empty | Gets the tasks; if empty, the first user with the right |
| Separate Bill Approver | off | The person who uploaded a bill cannot approve it |
| Check Electronic Invoices | off | Checks and approval also for imported electronic invoices, without AI |

## Access rights

| Right | Can |
|---|---|
| Invoicing | Upload, correct, read again, see anomalies |
| Bill Approver (*Settings > Users*, section Bill Agent) | Also approve, reject and accept anomalies. The administrator has it from the start |
| Read-only accounting | See everything, change nothing |
