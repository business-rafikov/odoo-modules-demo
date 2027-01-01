# Security and privacy

## What leaves your server

| Connection | Receives |
|---|---|
| External AI service | The whole document, the name, VAT number, country and currency of your company, and the search results the model asks for: vendor names, VAT numbers and cities, earlier bills of the vendor with amounts, tax and account names, open orders |
| Local model | The same data, but only to the address you entered |
| Scripted | Nothing |

Check with your data protection officer before you use an external service. The modules do not change where Odoo stores its own data.

## Protection

| Risk | Protection |
|---|---|
| A bill is posted unchecked | Every route is blocked without a valid approval: button, mass action, API, scheduled posting, recurring bills, credit notes made from a bill, automatic posting, code with administrator rights |
| A bill is changed after the approval | The stored fingerprint no longer matches |
| A user forges an approval | Approval fields cannot be written by users; runs and anomalies are read-only for everybody |
| Instructions hidden in an invoice | The AI can only read and propose. Its proposal is validated, checked and approved like any other |
| The AI invents or finds foreign records | Only IDs found by its own searches are accepted, which use the user's rights and company |
| A forged bank account | The AI cannot create or trust accounts. A different account blocks the bill, and is not written to it |
| The vendor sees internal remarks | Anomalies and notes are internal; the portal has no access |
| The key is stolen | Readable only by administrators, never logged, removed from error messages, or kept outside the database in an environment variable |
| The document goes to a wrong server | Only administrators set the address; redirects are refused; never a silent change of the connection |
| Run-away cost | Limits on answers, tokens, time, attempts, size and pages |

## What is not protected

- Bills that a person enters by hand are not covered, and electronic invoices only if the setting is on.
- A user with invoicing rights can delete a draft read by the agent and enter it by hand. The approval is a control against mistakes of the AI and against fraud from outside. It does not replace the separation of duties among your own staff.
- Payments are not checked. They follow Odoo's normal process.
- Server administrators and people with access to the database can change anything.
- The uploaded documents, the proposals and the steps of the agent stay in the database as long as the bill does.
- The output of an AI can be wrong. It is not accounting, tax or legal advice.
