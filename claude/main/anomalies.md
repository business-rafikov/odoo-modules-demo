# Anomaly reference

**Blocking** anomalies must be corrected, or accepted by an approver with a reason, before the bill can be approved. **Warnings** and **information** only inform.

All checks except the last two are calculations without AI. They run after reading, after every change and at the moment of approval.

| Type | Code | Found when | Severity |
|---|---|---|---|
| Possible duplicate | `DUPLICATE` | Same vendor and number, also if written differently (`INV-100`, `INV 100`), or the same file again, or same vendor, date and amount while a number is missing | Blocking |
| | | Same vendor, date and amount with another number | Warning |
| Bank account not verified | `BANK_CHANGED` | The account on the document is not known for the vendor | Blocking |
| | | No verified account is known for this vendor yet | Warning |
| Totals do not match | `TOTAL_MISMATCH` | The printed amounts do not add up, or the bill differs from the printed amounts or currency. Rounding of a few cents is allowed | Blocking |
| Vendor not confirmed | `VENDOR_UNKNOWN` | No vendor, or neither name, VAT number nor bank account confirm the one the AI chose | Blocking |
| VAT number | `VAT_MISMATCH` | It differs from the vendor's, or is not a valid EU number | Warning |
| Unusual amount | `AMOUNT_UNUSUAL` | More than three times, or less than a third of, the vendor's usual amount (from 3 earlier bills), or Odoo's own check | Warning |
| Suspicious date | `DATE_SUSPICIOUS` | In the future, more than a year old, or due before the date of the bill | Warning |
| Purchase order | `PO_MISMATCH` | Other price, more than ordered or received, not ordered, already billed, or unknown order (purchase add-on) | Warning |
| Uncertain reading | `LOW_CONFIDENCE` | The AI was not sure, a number or total is missing, or a date was converted from another calendar | Warning |
| Remark of the AI | `AI_OBSERVATION` | Anything else the AI noticed. An opinion, not a fact | Information |

A bank account counts as known if somebody marked it as trusted in Odoo, or if it was used on an earlier posted bill of the vendor.

## States

| State | Meaning |
|---|---|
| Open | Needs attention |
| Corrected | The check no longer finds it |
| Accepted by an approver | Stays accepted only while the facts are the same. If the amount changes again, a new anomaly appears |

## What the checks cannot find

- A wrong account or tax that still gives the right total.
- A wrong text in a description.
- A forged invoice with a known vendor, known bank account and a plausible amount.
- VAT numbers outside the EU are compared, but not validated.
