# Security and privacy

## What leaves your server

| Connection | Receives |
|---|---|
| External AI service | The whole document, the name, VAT number, country and currency of your company, and the search results the model asks for: vendor names, VAT numbers and cities, earlier bills of the vendor with amounts, tax and account names, open orders |
| Local model | The same data, but only to the address you entered |
| Scripted | Nothing |
| NOWPayments, only in live mode | Your login, the wallet address, network, memo, coin and amount, currency and amount of the bill, and the number of the payout. Not the name of the vendor and not the invoice |

Check with your data protection officer before you use an external service. The modules do not change where Odoo stores its own data.

## Protection

| Risk | Protection |
|---|---|
| A checked bill is posted without approval | Every route is blocked without a valid approval: button, mass action, API, scheduled posting, recurring bills, credit notes made from a bill, automatic posting, code with administrator rights |
| A bill is changed after the approval | The stored fingerprint no longer matches |
| A user forges an approval | Approval fields cannot be written by users; checks and anomalies are read-only for everybody |
| Instructions hidden in an invoice | The AI has [no tool that changes anything](ai.md#tools), and its proposal is checked and approved like any other |
| The AI invents or finds foreign records | [Only records found by its own searches](ai.md#tools) are accepted |
| A forged bank account | The AI cannot create or trust accounts. A different account blocks the bill, and is not written to it |
| The vendor sees internal remarks | Anomalies and notes are internal; the portal has no access |
| The key is stolen | Readable only by administrators, never logged, removed from error messages, or kept outside the database in an environment variable |
| The document goes to a wrong server | Only administrators set the address; redirects are refused; never a silent change of the connection |
| Run-away cost | [Usage limits](installation.md#usage-limits) |

## Stablecoin payouts

> No real payment was ever made with this module.

| Risk | Protection |
|---|---|
| A forged invoice names another wallet | The money goes only to the wallet saved and verified in Odoo. A difference blocks |
| The person who prepares a payout enters a wrong or convenient "wallet on the invoice" | It can only stop a payout, never choose the recipient. What the bill agent read counts as well. Without the agent, the approver should look at the invoice too |
| A similar-looking address | The complete address is compared, and similar ones are named as such |
| Somebody changes a saved wallet | Verified wallets cannot be changed; a new one must be verified, and is blocked as changed since the last payment |
| One person pays themselves | Preparing and approving are separate, limits cannot be overridden, NOWPayments wants a code and its own whitelist of wallets |
| Payment twice | One open payout per bill, comparison with paid bills three times, no repeated request after a lost answer, no other payment while one is under way |
| NOWPayments reports another address, coin or amount | The payout stops before the code can be entered |
| The server is taken over | The secret of the second factor is not stored in Odoo. The limits at NOWPayments remain |
| A copy of the database pays | [Neutralized copies](installation.md#stablecoin-payouts) cannot pay |

The balance at NOWPayments is held by that company, not by you. Keep only what you need for the next payouts there.

## What is not protected

- After a bill is posted, Odoo's own rules apply. Compare the bank account again when you pay by bank.
- Bills that a person enters by hand, and electronic invoices, are checked only on request, unless the setting of the bill checks says otherwise.
- Payouts without the bill checks: bills then follow Odoo's normal posting, without an approval of the bill. The payout itself always needs its approver.
- Unless all new bills are checked, a user with invoicing rights can delete a checked draft and enter it again by hand. The approval is a control against mistakes of the AI and against fraud from outside. It does not replace the separation of duties among your own staff.
- Payments by bank are not checked. They follow Odoo's normal process. Payouts sent in the dashboard of NOWPayments are unknown to Odoo.
- Whether a wallet belongs to the vendor, to a sanctioned person or to a criminal is not checked.
- Server administrators and people with access to the database can change anything.
- The uploaded documents, the proposals and the steps of the agent stay in the database as long as the bill does.
- The output of an AI can be wrong. It is not accounting, tax or legal advice.
