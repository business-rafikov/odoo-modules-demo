from datetime import timedelta

from odoo import Command, fields
from odoo.tests import new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

IBAN = 'NL91ABNA0417164300'
OTHER_IBAN = 'DE89370400440532013000'
VAT = 'BE0477472701'


class BillCheckCommon(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.today = fields.Date.context_today(cls.env.user)
        groups = 'account.group_account_invoice'
        cls.clerk = new_test_user(cls.env, 'clerk', groups, company_id=cls.company.id)
        cls.approver = new_test_user(
            cls.env, 'approver', 'krafikov_account_bill_check.group_bill_approver', company_id=cls.company.id,
        )
        cls.company.krafikov_bill_approver_id = cls.approver
        cls.vendor = cls.env['res.partner'].create({
            'name': "Example Paper BV", 'vat': VAT, 'supplier_rank': 1,
            'bank_ids': [Command.create({'account_number': IBAN, 'allow_out_payment': True})],
        })
        cls.tax = cls.env['account.tax'].create({
            'name': "21% test", 'amount': 21, 'type_tax_use': 'purchase', 'company_id': cls.company.id,
        })
        cls.account = cls.company_data['default_account_expense']

    @classmethod
    def proposal(cls, **values):
        """What is read from a document: two lines, 300.00 plus 21% tax."""
        return {
            'document_type': 'invoice',
            'vendor_id': cls.vendor.id,
            'vendor_name': "Example Paper B.V.",
            'vendor_vat': VAT,
            'vendor_bank_account': IBAN,
            'invoice_number': 'INV-100',
            'currency': cls.company.currency_id.name,
            'payment_reference': 'INV-100',
            'purchase_order_reference': '',
            'invoice_date': str(cls.today - timedelta(days=5)),
            'due_date': str(cls.today + timedelta(days=25)),
            'total_untaxed': '300.00',
            'total_tax': '63.00',
            'total': '363.00',
            'lines': [cls.line(), cls.line(description="Delivery", quantity='1', unit_price='100.00')],
            'vendor_wallets': [],
            'uncertain_fields': [],
            'observations': [],
            **values,
        }

    @classmethod
    def line(cls, **values):
        return {
            'description': "Paper", 'quantity': '4', 'unit_price': '50.00', 'discount_percent': '0',
            'tax_ids': [cls.tax.id], 'account_id': 0, **values,
        }

    def make_pdf(self, title='Invoice'):
        return f'%PDF-1.4 {title}'.encode()

    def read_bill(self, user=None, content=None, **values):
        """A checked draft, as if something had read a document and filled it in."""
        proposal = self.proposal(**values)
        env = self.env(user=user or self.clerk)
        attachment = env['ir.attachment'].create({
            'name': 'invoice.pdf', 'raw': content or self.make_pdf(), 'mimetype': 'application/pdf',
        })
        currency = env['res.currency'].search([('name', '=', proposal['currency'])])
        account = self.vendor.bank_ids.filtered(
            lambda bank: bank.sanitized_account_number == proposal['vendor_bank_account'] and bank.partner_id.id == proposal['vendor_id'],
        )
        bill = env['account.move'].create({
            'move_type': 'in_refund' if proposal['document_type'] == 'credit_note' else 'in_invoice',
            'partner_id': proposal['vendor_id'], 'ref': proposal['invoice_number'],
            'invoice_date': proposal['invoice_date'], 'invoice_date_due': proposal['due_date'],
            'invoice_payment_term_id': False, 'currency_id': currency.id, 'partner_bank_id': account.id,
            'import_source_attachment_id': attachment.id,
            'invoice_line_ids': [Command.create({
                'name': line['description'], 'quantity': float(line['quantity']),
                'price_unit': float(line['unit_price']), 'tax_ids': [Command.set(line['tax_ids'])],
            }) for line in proposal['lines']],
        })
        check = bill._krafikov_create_check(
            attachment, proposal={**proposal, 'applied_partner_id': proposal['vendor_id']},
        )
        bill._krafikov_require_approval(check)
        bill._krafikov_refresh_checks()
        bill._krafikov_schedule_approval()
        self.env.invalidate_all()
        return bill.with_env(self.env)

    def approve(self, bill, user=None):
        bill = bill.with_user(user or self.approver)
        return bill.with_context(krafikov_seen_fingerprint=bill.krafikov_fingerprint).action_krafikov_approve()

    def anomalies(self, bill, state='open'):
        return bill.sudo().krafikov_check_id.anomaly_ids.filtered(lambda anomaly: anomaly.state == state)

    def codes(self, bill, state='open'):
        return sorted(self.anomalies(bill, state).mapped('code'))

    def posted_bill(self, **values):
        """An ordinary bill entered by hand, which needs no approval."""
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.vendor.id,
            'invoice_date': self.today - timedelta(days=40),
            'ref': 'OLD-1',
            'invoice_line_ids': [Command.create({
                'name': "Paper", 'price_unit': 300, 'tax_ids': [Command.set(self.tax.ids)],
            })],
            **values,
        })
        bill.action_post()
        return bill
