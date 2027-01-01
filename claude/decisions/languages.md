# Decisions: languages of the invoices

Invoices arrive as PDF or image in English, Portuguese, Russian, Arabic, Amharic, Chinese, Myanmar, Tamil and Vietnamese. All must be supported (owner).

| Decision | Source | Reason |
|---|---|---|
| No list of allowed languages; others may be read too, but nothing is made for them | developer | The AI model recognises the language itself |
| The code treats only scripts of the nine languages specially | owner | A PDF in Hindi or Thai, for example, can be misread by a model that cannot open PDF files itself |
| Names and descriptions stay in the script of the document and are not translated | developer | The bill must be comparable with the document |
| Remarks of the AI are written in the language of the responsible user | developer | The approver must understand them |
| Digits of other scripts become 0-9 in numbers, references and bank accounts | developer | Otherwise duplicates and changed bank accounts would go unnoticed |
| Ethiopian, Hijri and Minguo dates are converted by a calculation, not by the AI, and the approver is told | developer | Models are unreliable at this. |
| A name in another script never confirms a vendor by itself; the VAT number or bank account must match, or a person decides | developer | Transliterations are ambiguous, and a wrong vendor means a wrong payment |

How well a model reads each language is only known after the [test with real AI](../dev/testing.md#phase-8-test-with-real-ai).
