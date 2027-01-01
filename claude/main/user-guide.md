# User guide

![A bill with a changed bank account](images/bill.png)

This page describes all modules together. Without the bill agent, skip the next section and begin with [Check a bill without the agent](#check-a-bill-without-the-agent). Without the bill checks, go to [Wallets of vendors](#wallets-of-vendors).

## Send in an invoice

- **Upload:** *Vendors > Bills > Upload*, or drop the file on the list. PDF, JPG and PNG are accepted.
- **Email:** send it to the email address of the purchase journal. Each PDF becomes its own bill.

The bill appears at once. The panel at the top says that the agent is reading and updates by itself.

Invoices can be in English, Portuguese, Russian, Arabic, Amharic, Chinese, Myanmar, Tamil, Vietnamese and other languages. Names and descriptions stay in the language of the document. Ethiopian and Hijri dates are converted, and the panel tells you so.

## Check a bill without the agent

Enter the bill, save it and choose *Check*. From then on, it needs an approval. An administrator can switch on that all new bills are checked.

Duplicates, the selected bank account, unusual amounts and dates are checked. Printed totals, VAT numbers and wallets can only be compared when the agent has read the document.

## Check and approve

You need the right *Bill Approver*. Each waiting bill is also a task in your activities.

1. Open the bill. The original document is shown next to it.
2. Read the panel. Each anomaly says what was expected and what was found. See the [anomaly reference](anomalies.md).
3. Compare vendor, number, dates, amounts and bank account with the document. **No anomaly does not mean no mistake.**
4. Correct mistakes directly on the bill. The checks run again when you save.
5. If a blocking anomaly is acceptable, choose *Accept with Reason* and write why. Your name, the time and the reason are stored.
6. Choose *Approve*, then *Post*. Or choose *Reject* and write why.

After a rejection, correct the bill and choose *Ask for Approval Again*.

**Any change after the approval cancels it.** Internal notes and messages do not count as a change.

## Wallets of vendors

1. *Vendors > Vendor Wallets*, or the page *Invoicing* of the vendor: enter network and address.
2. Ask the vendor for the address in another way than the invoice, for example on a phone number you already have.
3. A wallet verifier, normally another person, chooses *Verify*, enters the address as received and writes how it was confirmed.

A verified wallet cannot be changed. For a new address, add a new wallet and archive the old one. With the bill agent, an invoice with any other wallet is blocked.

## Pay in stablecoins

> No real payment was ever made with this module. Transfers of stablecoins generally cannot be taken back.

![A payout that was stopped](images/payout.png)

1. On a posted bill, choose *Pay in Stablecoin*, then wallet and coin. Enter the wallet printed on the invoice, copied from the invoice and not from Odoo. If the bill agent read one, it is shown there and nothing has to be entered. Nothing is sent yet.
2. Another person, a *Payout Approver*, compares the **whole** address and reads the [anomalies](anomalies.md#before-a-stablecoin-payout). The first payment to a wallet always needs a reason.
3. They choose *Approve*. Odoo requests the payout at NOWPayments, which waits for a code.
4. They choose *Enter Code* and type the code of NOWPayments. **Now the money leaves.**
5. Odoo asks for the status every few minutes. When the money was sent, it stores the transaction hash and enters the payment of the bill. Book the network fee by hand.

| You see | Do this |
|---|---|
| Unclear | The answer of NOWPayments got lost. Do not pay in another way. Odoo searches for the payout. If it is not found after two hours, a payout approver can cancel it |
| Failed, may still be sent | Do not pay again. Ask the support of NOWPayments |
| Rejected by NOWPayments | Nothing was sent. You can prepare a new payout |
| "The code was not accepted" | Try again, at most five times. Without a code, NOWPayments rejects the payout after an hour |
| "The quote is too old" | *Update Quote*, and check the amount |

## Find bills

The list has a column for the [flag](anomalies.md#flags) and for the approval, and the filters *Waiting for Approval*, *With Anomalies*, *Red Flag*, *Yellow Flag* and *Agent Failed*. The column for the highest severity can be switched on. *Vendors > Bill Anomalies* lists all findings, for example everything that was accepted by an approver.

## When something goes wrong

| You see | Do this |
|---|---|
| The agent could not read the document | Fill in the bill by hand, or choose *Reload Data* at the top to read it again. It still needs an approval |
| "The bill has changed since you opened it" | Reload the page and check again |
| "A new anomaly was found" | Another bill changed the picture, for example one with the same number. Check it, then approve again |
| The vendor is missing | Select it, or create it. The agent never creates vendors |
| The panel says "reading" for a long time | After a temporary failure the agent waits some minutes before it tries again. Otherwise ask the administrator to check the scheduled job *Bill Agent: read waiting documents* |
