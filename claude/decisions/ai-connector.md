# Decisions: AI connector

| Decision | Source | Reason |
|---|---|---|
| Write our own connector | owner | No [existing connector](../dev/feasibility.md#are-there-free-ai-connectors-we-could-reuse) fits Odoo 20.0 Community, local models and a proprietary licence together |
| It switches between external paid models and local models | owner | |
| Default model: the basic Haiku model (Claude Haiku 5.5, `claude-haiku-5-5`) | owner | For testing |
| No silent switching: a failing local model never causes an invoice to be sent to an external service | plan | Privacy |
| All limits of AI usage are configurable on a settings page of the connector: per company for a task, per connection for a single answer | owner |  |
| The AI model itself recognises PDF and image invoices; there is no separate OCR program. Models that cannot open PDF files receive the text, or images of the pages if the text is missing or unreliable | developer | Confirmed to the owner on request |
| The agent loop runs inside Odoo, not on a hosted agent service | plan | A hosted agent would have to be set up in every customer's account |
| Real AI is called only in the last phase, after the owner has approved all earlier phases | owner | |
| PDF pages are drawn with PDFium (`pypdfium2`, permissive licence) | developer | The text inside Arabic, Myanmar and Tamil PDFs comes out damaged, so models without PDF support must see the page |
