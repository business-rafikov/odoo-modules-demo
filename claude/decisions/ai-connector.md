# Decisions: AI connector

| Decision | Source | Reason |
|---|---|---|
| Write our own connector | owner | No [existing connector](../dev/feasibility.md#are-there-free-ai-connectors-we-could-reuse) fits Odoo 20.0 Community, local models and a proprietary licence together |
| It switches between external paid models and local models | owner | |
| Default model: the basic Haiku model (Claude Haiku 5.5, `claude-haiku-5-5`) | owner | For testing |
| No silent switching: a failing local model never causes an invoice to be sent to an external service | plan | Privacy |
| All limits of AI usage are configurable on a settings page of the connector: per company for a task, per connection for a single answer | owner |  |
| Budgets of tokens per hour, day and month for each company. When one is used up, documents wait for the next period | owner | Without them, a flood of documents could cause any cost |
| Budgets count tokens, not money, and a task that has begun is finished | developer, agreed with the owner | Prices differ and change. Stopping a task would waste what was already paid |
| The AI model itself recognises PDF and image invoices; there is no separate OCR program. [Details](../main/ai.md#how-documents-are-read) | developer | Confirmed to the owner on request |
| The agent loop runs inside Odoo, not on a hosted agent service | plan | A hosted agent would have to be set up in every customer's account |
| Real AI is called only in the last phase, after the owner has approved all earlier phases. Approved and done on 2027-01-01 | owner | |
| Important values are confirmed by the text of the PDF or a second reading, clear mistakes with separators are corrected, small images get a warning, and the AI reports only what matters | owner, details proposed by the developer | The test with real AI showed wrong invoice numbers that nobody was warned about |
| PDF files with right-to-left text are sent as images | developer | Their text had the invoice number turned round |
| PDF pages are drawn with PDFium (`pypdfium2`, permissive licence) | developer | The text inside Arabic, Myanmar and Tamil PDFs comes out damaged, so models without PDF support must see the page |
