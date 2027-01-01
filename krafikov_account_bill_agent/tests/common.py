import json

from odoo.addons.krafikov_account_bill_agent.demo.sample_invoices import make_invoice_pdf
from odoo.addons.krafikov_account_bill_check.tests.common import BillCheckCommon


class BillAgentCommon(BillCheckCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.connection = cls.env['krafikov.ai.connection'].create({
            'name': "Scripted", 'provider': 'scripted', 'script': '{}',
        })
        cls.company.krafikov_ai_connection_id = cls.connection
        # Most scripts have the answers of one reading only.
        cls.company.krafikov_read_twice = False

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
        self.env['krafikov.bill.check'].sudo()._cron_read_documents()
        self.env.invalidate_all()

    def read_bill(self, steps=None, user=None, name='invoice.pdf', content=None, **values):
        self.script(steps or self.steps(**values))
        bill = self.upload(user=user, name=name, content=content)
        self.process()
        return bill
