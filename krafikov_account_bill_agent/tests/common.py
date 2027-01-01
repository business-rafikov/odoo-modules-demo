import json
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.krafikov_account_bill_agent.lib.sample_invoices import make_invoice_pdf

IBAN = 'NL91ABNA0417164300'
OTHER_IBAN = 'DE89370400440532013000'
VAT = 'BE0477472701'


class BillAgentCommon(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.connection = cls.env['krafikov.ai.connection'].create({
            'name': "Scripted", 'provider': 'scripted', 'script': '{}',
        })
        cls.company.krafikov_ai_connection_id = cls.connection
        cls.today = fields.Date.context_today(cls.env.user)
        groups = 'account.group_account_invoice'
        cls.clerk = new_test_user(cls.env, 'clerk', groups, company_id=cls.company.id)
        cls.approver = new_test_user(
            cls.env, 'approver', 'krafikov_account_bill_agent.group_bill_approver', company_id=cls.company.id,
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
        """What a model hands in: two lines, 300.00 plus 21% tax."""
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

    @classmethod
    def call(cls, name, /, **arguments):
        return {'tool_calls': [{'name': name, 'arguments': arguments}]}

    def steps(self, proposal=None, **values):
        proposal = proposal or self.proposal(**values)
        return [
            self.call(
                'search_vendor', name=proposal['vendor_name'], vat=proposal['vendor_vat'],
                bank_account=proposal['vendor_bank_account'],
            ),
            self.call('search_taxes', rate=''),
            self.call('submit_bill', **proposal),
        ]

    def script(self, steps, name='*'):
        self.connection.script = json.dumps({name: steps})

    def make_pdf(self, title='Invoice'):
        return make_invoice_pdf({
            'title': title, 'vendor': ["Example Paper BV"], 'buyer': ["Buyer"], 'info': [("Number", "INV-100")],
            'lines': [("Paper", 4, '50.00', '200.00')], 'totals': [("Total", '363.00')], 'footer': [],
        })

    def upload(self, content=None, name='invoice.pdf', mimetype='application/pdf', user=None):
        """Upload a document like the button on the dashboard does."""
        env = self.env(user=user or self.clerk)
        attachment = env['ir.attachment'].create({
            'name': name, 'raw': content or self.make_pdf(), 'mimetype': mimetype,
        })
        return env['account.journal'].with_context(
            default_move_type='in_invoice', default_journal_id=self.company_data['default_journal_purchase'].id,
        )._create_document_from_attachment(attachment.ids)

    def process(self):
        self.env['krafikov.bill.agent.run'].sudo()._cron_read_documents()
        self.env.invalidate_all()

    def read_bill(self, steps=None, user=None, name='invoice.pdf', content=None, **values):
        self.script(steps or self.steps(**values))
        bill = self.upload(user=user, name=name, content=content)
        self.process()
        return bill

    def approve(self, bill, user=None):
        bill = bill.with_user(user or self.approver)
        return bill.with_context(krafikov_seen_fingerprint=bill.krafikov_fingerprint).action_krafikov_approve()

    def anomalies(self, bill, state='open'):
        return bill.sudo().krafikov_run_id.anomaly_ids.filtered(lambda anomaly: anomaly.state == state)

    def codes(self, bill, state='open'):
        return sorted(self.anomalies(bill, state).mapped('code'))

    def posted_bill(self, **values):
        """An ordinary bill entered by hand, which the agent does not cover."""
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
