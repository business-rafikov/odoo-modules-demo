# User guide

![A bill with a changed bank account](images/bill.png)

## Send in an invoice

- **Upload:** *Vendors > Bills > Upload*, or drop the file on the list. PDF, JPG and PNG are accepted.
- **Email:** send it to the email address of the purchase journal. Each PDF becomes its own bill.

The bill appears at once. The panel at the top says that the agent is reading and updates by itself.

Invoices can be in English, Portuguese, Russian, Arabic, Amharic, Chinese, Myanmar, Tamil, Vietnamese and other languages. Names and descriptions stay in the language of the document. Ethiopian and Hijri dates are converted, and the panel tells you so.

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

## Find bills

The list has a column for the highest severity and for the approval, and the filters *Waiting for Approval*, *With Anomalies* and *Agent Failed*. *Vendors > Bill Anomalies* lists all findings, for example everything that was accepted by an approver.

## When something goes wrong

| You see | Do this |
|---|---|
| The agent could not read the document | Fill in the bill by hand, or choose *Reload Data* at the top to read it again. It still needs an approval |
| "The bill has changed since you opened it" | Reload the page and check again |
| "A new anomaly was found" | Another bill changed the picture, for example one with the same number. Check it, then approve again |
| The vendor is missing | Select it, or create it. The agent never creates vendors |
| The panel says "reading" for a long time | After a temporary failure the agent waits some minutes before it tries again. Otherwise ask the administrator to check the scheduled job *Bill Agent: read waiting documents* |
