# Anomaly reference

**Blocking** anomalies must be corrected, or accepted by an approver with a reason, before the bill can be approved. **Warnings** and **information** only inform.

All checks except the last two are calculations without AI, and work without the bill agent. Those that compare with the document (totals, VAT number, wallets, printed bank account) need the agent, which reads it. They run after reading, after every change and at the moment of approval.

| Type | Code | Found when | Severity |
|---|---|---|---|
| Possible duplicate | `DUPLICATE` | Same vendor and number, also if written differently (`INV-100`, `INV 100`), or the same file again, or same vendor, date and amount while a number is missing | Blocking |
| | | Same vendor, date and amount with another number | Warning |
| Bank account not verified | `BANK_CHANGED` | The account on the document is not known for the vendor | Blocking |
| | | No verified account is known for this vendor yet | Warning |
| Wallet address not verified | `WALLET_CHANGED` | A wallet on the document is not the verified one of the vendor, looks similar to it, has another network or memo, belongs to another vendor, or appears although the vendor was always paid by bank | Blocking |
| | | No verified wallet and no bank account is known yet | Warning |
| Wallet address not valid | `WALLET_INVALID` | Wrong length, characters or checksum, or it does not fit the network | Warning |
| Totals do not match | `TOTAL_MISMATCH` | The printed amounts do not add up, or the bill differs from the printed amounts or currency. Rounding of a few cents is allowed | Blocking |
| Vendor not confirmed | `VENDOR_UNKNOWN` | No vendor, or neither name, VAT number nor bank account confirm the one the AI chose | Blocking |
| VAT number | `VAT_MISMATCH` | It differs from the vendor's, or is not a valid EU number | Warning |
| Unusual amount | `AMOUNT_UNUSUAL` | More than three times, or less than a third of, the vendor's usual amount (from 3 earlier bills), or Odoo's own check | Warning |
| Suspicious date | `DATE_SUSPICIOUS` | In the future, more than a year old, or due before the date of the bill | Warning |
| Purchase order | `PO_MISMATCH` | Other price, more than ordered or received, not ordered, already billed, or unknown order (only with Purchase) | Warning |
| Uncertain reading | `LOW_CONFIDENCE` | The AI was not sure, [two readings differ](ai.md#important-values-are-confirmed), the image is small, a number or total is missing, or a date was converted from another calendar | Warning |
| Remark of the AI | `AI_OBSERVATION` | Anything else the AI noticed. An opinion, not a fact | Information |

A bank account counts as known if somebody marked it as trusted in Odoo, or if it was used on an earlier posted bill of the vendor.

## How names and numbers are compared

The same company or number is often written in different ways. Fixed code in `krafikov_common/lib/matching.py` decides whether two values mean the same. It calls no AI.

| Compared | Treated as equal | Kept apart |
|---|---|---|
| Bank accounts, invoice and order numbers | Other spaces, punctuation, upper or lower case, or digits of another script: `sa03 8000-0000` and `SA0380000000`, `၀၁၂` and `012` | Any other letter or digit |
| VAT numbers | The same, and if only one has the country code: `BE0477472701` and `0477.472.701` | Two different country codes |
| Company names | Other case, accents, punctuation or legal form (Ltd, Lda., ООО, 有限公司): `ООО «Северный Ветер»` and `Северный ветер, ООО`. Small typing errors in names of 8 letters or more | Short names with one different letter (Acme, Acne). Chinese names with one different character |

- Names in different scripts are never equal, for example a Russian name and its spelling in Latin letters. See the [decision](../decisions/languages.md).
- The list of legal forms is not complete. If one is missing, a name that differs only by it may not be recognised. The vendor is then not found by name, or a person gets a warning too many.

The comparison is used with and without AI:

| Moment | Use | Needs the agent |
|---|---|---|
| The AI asks for the vendor | The tool [`search_vendor`](ai.md#tools) compares the values that the AI read with the vendors in Odoo | Yes |
| A bill is checked against the document | Bank account, VAT number, vendor and order number | Yes |
| A bill is checked against other bills | Duplicates, also for bills entered by hand, and before a stablecoin payout | No |

Why this is not left to the AI is in the [decisions](../decisions/anomalies-and-approval.md).

## Flags

Each waiting bill also gets a flag, so that you see in the list what to look at first. An administrator sets the rules on *Settings > Bill Checks*. These are the defaults:

| Rule | Default |
|---|---|
| Most severe open anomaly | Blocking: red. Warning: yellow. Information: none |
| Number of open warnings and blocking anomalies | From 3, one level higher |
| Total of a bill with open anomalies | From 5,000, one level higher |
| Total of a bill without anomalies | Off. Otherwise yellow from this amount |

The flag changes when anomalies are solved or accepted. It never changes what blocks an approval.

## Before a stablecoin payout

> No real payment was ever made with this module.

A transfer of stablecoins is final. These checks run when a payout is prepared, when it is approved and once more before the money is released.

| Type | Code | Found when | Severity |
|---|---|---|---|
| New wallet | `WALLET_NEW` | Nothing was paid to this vendor in stablecoins yet | Blocking |
| Wallet changed since the last payment | `WALLET_CHANGED` | The last payout went to another address, network or memo | Blocking |
| Wallet differs from the invoice | `WALLET_DIFFERS` | The saved wallet is not the one on the invoice, as read by the agent or entered by the person who prepared the payout | Blocking |
| No wallet on the invoice | `WALLET_NOT_PRINTED` | The agent read none and nobody entered one. Compare by hand | Warning |
| Possibly paid already | `DUPLICATE_PAID` | A bill with the same number or file, or the same vendor, amount and date, was paid by bank or in stablecoins, or this bill already had a payout | Blocking |
| Wallet of several vendors | `WALLET_SHARED` | The same address is saved for another vendor | Blocking |
| Unusual exchange rate | `RATE_UNUSUAL` | The quote differs from the rate in Odoo by more than the [allowed deviation](installation.md#stablecoin-payouts) | Blocking |

If the bill checks are installed, the payout also says how many anomalies of the **bill** are open or were accepted, with a link to the bill. This only informs the payout approver and blocks nothing, because a bill approver has already decided about them.

## States

| State | Meaning |
|---|---|
| Open | Needs attention |
| Corrected | The check no longer finds it |
| Accepted by an approver | Stays accepted only while the facts and the severity are the same. If the amount changes again, a new anomaly appears |

## What the checks cannot find

- A wrong account or tax that still gives the right total.
- A wrong text in a description.
- A forged invoice with a known vendor, known bank account and a plausible amount.
- Who owns a wallet. Checksums find typing mistakes, not fraud. Solana addresses, and Ethereum-type addresses in small letters only, have no checksum at all.
- Wallets that appear only as a QR code.
- VAT numbers outside the EU are compared, but not validated.
