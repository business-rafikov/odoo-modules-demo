"""Demo documents: four invoices that the scripted connection reads without any AI."""
import hashlib
import json
from datetime import timedelta

from odoo import Command, api, fields, models

from odoo.addons.krafikov_account_vendor_wallet.lib.wallets import tron_address

from .sample_invoices import make_invoice_pdf

VENDOR_ACCOUNT = 'NL91ABNA0417164300'
OTHER_ACCOUNT = 'DE89370400440532013000'
# Made from a text. Nobody has the key of these wallets, so money sent there would be lost.
VENDOR_WALLET = tron_address(hashlib.sha256(b'krafikov demo vendor').digest()[:20])
OTHER_WALLET = tron_address(hashlib.sha256(b'krafikov demo fraud').digest()[:20])


class KrafikovBillAgentDemo(models.AbstractModel):
    """Creates the demo data. Odoo calls it only when a database is created with demo data."""
    _name = 'krafikov.bill.agent.demo'
    _description = "Demo Data of the Bill Agent"

    @api.model
    def _create_demo(self):
        env = self.env
        company = env.company
        journal = env['account.journal'].search([('type', '=', 'purchase'), ('company_id', '=', company.id)], limit=1)
        if not journal:
            return
        today = fields.Date.context_today(env.user)
        currency = company.currency_id.name
        vendor = env['res.partner'].create({
            'name': "Demo Paper Supplies BV",
            'vat': 'BE0477472701',
            'supplier_rank': 1,
            'street': "Papierstraat 1",
            'city': "Brussels",
            'country_id': env.ref('base.be').id,
            'bank_ids': [Command.create({'account_number': VENDOR_ACCOUNT, 'allow_out_payment': True})],
        })
        wallet = env['krafikov.partner.wallet'].create({
            'partner_id': vendor.id, 'network': 'tron', 'address': VENDOR_WALLET,
        })
        wallet.sudo().write({
            'verified': True, 'verified_by_id': env.ref('base.user_admin').id, 'verified_on': fields.Datetime.now(),
            'verification_note': "Invented for the demo",
        })
        connection = env['krafikov.ai.connection'].create({'name': "Demo (scripted, no AI)", 'provider': 'scripted'})
        scripts = {}
        attachments = env['ir.attachment']
        for name, number, account, printed_total, wallets in (
            ('demo-clean.pdf', 'DP-1001', VENDOR_ACCOUNT, 480, []),
            ('demo-changed-bank-account.pdf', 'DP-1002', OTHER_ACCOUNT, 530, []),
            ('demo-wrong-total.pdf', 'DP-1003', VENDOR_ACCOUNT, 850, []),
            ('demo-changed-wallet.pdf', 'DP-1004', '', 720, [OTHER_WALLET]),
        ):
            # Only the third document does not add up.
            quantity = {'DP-1001': 20, 'DP-1002': 25, 'DP-1003': 30, 'DP-1004': 35}[number]
            invoice_date, due_date = today - timedelta(days=3), today + timedelta(days=27)
            lines = [("Copy paper A4, box", quantity, 19), ("Delivery", 1, 100 if quantity == 20 else 55)]
            untaxed = sum(amount * price for _name, amount, price in lines)
            attachments |= env['ir.attachment'].create({'name': name, 'raw': make_invoice_pdf({
                'title': "Invoice",
                'vendor': [vendor.name, vendor.street, vendor.city, f"VAT {vendor.vat}"],
                'buyer': ["Bill to:", company.name],
                'info': [("Invoice number", number), ("Invoice date", invoice_date), ("Due date", due_date), *([("IBAN", account)] if account else []),
                    *[("USDT (TRC-20)", address) for address in wallets],
                ],
                'lines': [(text, amount, f'{price:.2f}', f'{amount * price:.2f}') for text, amount, price in lines],
                'totals': [("Total", f'{printed_total:.2f} {currency}')],
                'footer': ["Invented document for the demo."],
            })})
            scripts[name] = [
                {'tool_calls': [{'name': 'search_vendor', 'arguments': {
                    'name': vendor.name, 'vat': vendor.vat, 'bank_account': account,
                }}]},
                {'tool_calls': [{'name': 'submit_bill', 'arguments': {
                    'document_type': 'invoice', 'vendor_id': vendor.id, 'vendor_name': vendor.name,
                    'vendor_vat': vendor.vat, 'vendor_bank_account': account, 'invoice_number': number,
                    'currency': currency, 'payment_reference': number, 'purchase_order_reference': '',
                    'invoice_date': str(invoice_date), 'due_date': str(due_date), 'total_untaxed': '', 'total_tax': '',
                    'total': f'{printed_total}.00', 'uncertain_fields': [], 'observations': [],
                    'vendor_wallets': [
                        {'address': address, 'network': 'TRC-20', 'token': 'USDT', 'memo': ''} for address in wallets
                    ],
                    'lines': [{
                        'description': text, 'quantity': str(amount), 'unit_price': str(price), 'discount_percent': '0',
                        'tax_ids': [], 'account_id': 0,
                    } for text, amount, price in lines],
                }}]},
            ]
            assert number == 'DP-1003' or untaxed == printed_total  # noqa: S101 - a mistake in the demo itself
        connection.script = json.dumps(scripts, indent=2)
        for attachment in attachments:
            bill = env['account.move'].create({'move_type': 'in_invoice', 'journal_id': journal.id})
            attachment.write({'res_model': 'account.move', 'res_id': bill.id})
            bill.message_post(attachment_ids=attachment.ids)
            bill.import_source_attachment_id = attachment
            bill._krafikov_queue_agent(attachment, connection_id=connection.id)._process()
