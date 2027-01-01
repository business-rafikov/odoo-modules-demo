# Decisions: stablecoin payouts

| Decision | Source | Reason |
|---|---|---|
| An additional module pays bills in stablecoins via NOWPayments | owner | |
| Checked before every payout: the wallet is new or changed since the last payment; the wallet on the invoice differs from the saved one; the bill looks like a duplicate of one already paid | owner | Transfers of stablecoins generally cannot be reversed |
| The module works without the bill agent and without AI | owner | |
| Without the agent, the person who prepares a payout enters the wallet printed on the invoice, and Odoo compares it. If it is missing, the approver is warned | developer | The comparison needs somebody who reads the invoice |
| With the agent, what the AI read and what a person entered are both compared. Neither can hide the other | developer | |
| **No tests with real payments.** The documentation says so prominently | owner | |
| A separate settings page describes everything the payment provider needs | owner | |
| All three checks block. An approver can accept them with a written reason | developer | Same rule as for bills. Also the first payment to a new wallet needs a decision |
| The money goes only to the wallet saved and verified in Odoo, never to an address read from an invoice | developer | The AI or a forged invoice cannot choose the recipient |
| A wallet is verified by entering the address once more, as received from the vendor in another way | developer | |
| The checks run three times: when the payout is prepared, approved and confirmed | developer | Another payment can happen in between |
| Simulation is the default mode. Copies of a database made with Odoo's neutralize function go back to it | developer | |
| The code of the second factor is typed by a person each time. Its secret cannot be stored in Odoo | developer | Otherwise Odoo alone could send money |
| The preparer cannot approve (can be switched off), and there are limits per payout and per 24 hours that no approver can override | developer | |
| One payout pays what is left of one bill | developer | Keeps every payout traceable to one document |
| A request whose answer got lost is never repeated. Odoo searches for it at NOWPayments, and a person decides | developer | NOWPayments warns of double payments |
| A scheduled job asks for the status. The webhook of NOWPayments is not used | owner, proposed by the developer | It could not replace the job, and would need a public address. [Comparison](../main/architecture.md#how-odoo-learns-the-status) |
| A payout shows how many anomalies its bill has, but not which. This is a notice and does not block | owner, details proposed by the developer | The payout approver may be another person. The modules stay independent |
| The network fee is shown, but booked by hand | developer | Its treatment depends on the accounting of the company |
