"""Synthetic invoices for the demo, the tests and the evaluation. All companies and numbers are invented."""
import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas


def make_invoice_pdf(invoice):
    """Draw a simple one-page invoice.

    :param dict invoice: ``title``, ``vendor`` (lines of text), ``buyer`` (lines of text), ``info`` (pairs),
        ``lines`` (description, quantity, unit price, amount), ``totals`` (pairs) and ``footer`` (lines of text)
    :rtype: bytes
    """
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=A4, invariant=1)
    canvas.setTitle(invoice['title'])
    canvas.setFont('Helvetica-Bold', 18)
    canvas.drawString(50, 780, invoice['title'])
    canvas.setFont('Helvetica', 10)
    for x, block in ((50, invoice['vendor']), (330, invoice['buyer'])):
        for index, text in enumerate(block):
            canvas.drawString(x, 745 - 14 * index, text)
    y = 650
    for label, value in invoice['info']:
        canvas.drawString(50, y, f'{label}: {value}')
        y -= 14
    y -= 20
    canvas.setFont('Helvetica-Bold', 10)
    for x, text in ((50, 'Description'), (330, 'Quantity'), (410, 'Unit price'), (490, 'Amount')):
        canvas.drawString(x, y, text)
    canvas.line(50, y - 4, 545, y - 4)
    canvas.setFont('Helvetica', 10)
    for line in invoice['lines']:
        y -= 18
        for x, text in zip((50, 330, 410, 490), line, strict=True):
            canvas.drawString(x, y, str(text))
    canvas.line(50, y - 8, 545, y - 8)
    y -= 12
    for label, value in invoice['totals']:
        y -= 16
        canvas.drawString(380, y, label)
        canvas.drawString(490, y, str(value))
    for index, text in enumerate(invoice['footer']):
        canvas.drawString(50, 120 - 14 * index, text)
    canvas.save()
    return buffer.getvalue()
