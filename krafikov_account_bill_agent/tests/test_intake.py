import base64
import io

from PIL import Image

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import BillAgentCommon


@tagged('post_install', '-at_install')
class TestIntake(BillAgentCommon):

    def test_upload_becomes_a_checked_draft(self):
        bill = self.read_bill()
        self.assertRecordValues(bill.sudo(), [{
            'state': 'draft', 'move_type': 'in_invoice', 'partner_id': self.vendor.id, 'ref': 'INV-100',
            'amount_untaxed': 300, 'amount_tax': 63, 'amount_total': 363, 'payment_reference': 'INV-100',
            'krafikov_approval_state': 'to_approve', 'krafikov_check_state': 'done', 'krafikov_severity': False,
            'partner_bank_id': self.vendor.bank_ids.id,
        }])
        self.assertEqual(str(bill.invoice_date), self.proposal()['invoice_date'])
        self.assertEqual(str(bill.invoice_date_due), self.proposal()['due_date'])
        self.assertEqual(bill.sudo().krafikov_check_id.user_id, self.clerk)
        activity = bill.sudo().activity_ids
        self.assertEqual(activity.user_id, self.approver)
        self.assertEqual(activity.activity_type_id, self.env.ref('krafikov_account_bill_check.mail_activity_type_approve'))

    def test_upload_waits_for_the_job(self):
        self.script(self.steps())
        bill = self.upload()
        self.assertEqual(bill.krafikov_check_state, 'queued')
        self.assertEqual(bill.krafikov_approval_state, 'to_approve')
        self.assertFalse(bill.invoice_line_ids)

    def test_images(self):
        for image_format in ('PNG', 'JPEG'):
            content = io.BytesIO()
            Image.new('RGB', (60, 80), 'white').save(content, format=image_format)
            self.script(self.steps(invoice_number=f'IMG-{image_format}'))
            bill = self.upload(content.getvalue(), f'scan.{image_format.lower()}', f'image/{image_format.lower()}')
            self.process()
            self.assertEqual(bill.ref, f'IMG-{image_format}')

    def test_email(self):
        self.script(self.steps())
        self.company.alias_domain_id = self.env['mail.alias.domain'].create({'name': 'bills.example.com'})
        alias = self.company_data['default_journal_purchase'].alias_id
        alias.write({
            'alias_domain_id': self.company.alias_domain_id.id, 'alias_name': 'test-bills', 'alias_contact': 'everyone',
        })
        pdf = base64.b64encode(self.make_pdf()).decode()
        mail = (
            f"From: supplier@example.com\nTo: {alias.alias_full_name}\nSubject: Invoice\nMessage-Id: <bill-agent-1@example.com>\n"
            "MIME-Version: 1.0\nContent-Type: multipart/mixed; boundary=B\n\n--B\nContent-Type: text/plain\n\nHello\n"
            '--B\nContent-Type: application/pdf; name="i.pdf"\nContent-Transfer-Encoding: base64\n'
            f'Content-Disposition: attachment; filename="i.pdf"\n\n{pdf}\n--B--\n'
        )
        self.env['mail.thread'].with_context(mail_channel_noautofollow=True).message_process('account.move', mail)
        bill = self.env['account.move'].search([], order='id desc', limit=1)
        self.assertEqual(bill.krafikov_check_state, 'queued')
        self.assertFalse(bill.krafikov_check_id.requested_by_id)
        self.process()
        self.assertEqual(bill.krafikov_check_id.user_id, self.approver)
        self.assertEqual(bill.ref, 'INV-100')
        self.assertEqual(bill.krafikov_approval_state, 'to_approve')

    def test_credit_note(self):
        bill = self.read_bill(document_type='credit_note')
        self.assertEqual((bill.move_type, bill.amount_total), ('in_refund', 363))
        self.assertEqual(self.codes(bill), [])

    def test_not_an_invoice(self):
        bill = self.read_bill(document_type='other', lines=[])
        self.assertEqual(bill.krafikov_check_state, 'failed')
        self.assertFalse(bill.invoice_line_ids)
        self.assertEqual(bill.krafikov_approval_state, 'to_approve')

    def test_disabled_and_customer_documents(self):
        self.company.krafikov_bill_agent_enabled = False
        self.assertFalse(self.upload().krafikov_check_id)
        self.company.krafikov_bill_agent_enabled = True
        attachment = self.env['ir.attachment'].create({'name': 'a.pdf', 'raw': self.make_pdf()})
        invoice = self.env['account.journal'].with_context(
            default_move_type='out_invoice', default_journal_id=self.company_data['default_journal_sale'].id,
        )._create_document_from_attachment(attachment.ids)
        self.assertFalse(invoice.krafikov_check_id)

    def test_electronic_invoice_wins_over_ai(self):
        def decode(move, file_data, new=False):
            move.ref = 'from-xml'

        Move = self.registry['account.move']
        base_class = next(c for c in Move.__mro__ if c.__module__.startswith('odoo.addons.account.') and '_get_edi_decoder' in c.__dict__) \
            if any(c.__module__.startswith('odoo.addons.account.') and '_get_edi_decoder' in c.__dict__ for c in Move.__mro__) \
            else next(c for c in Move.__mro__ if c.__name__ == 'AccountDocumentImportMixin' and '_get_edi_decoder' in c.__dict__)
        self.patch(base_class, '_get_edi_decoder', lambda *args, **kwargs: {'priority': 20, 'decoder': decode})
        bill = self.upload()
        self.assertEqual(bill.ref, 'from-xml')
        self.assertFalse(bill.krafikov_approval_state)
        self.company.krafikov_bill_check_scope = 'imported'
        bill = self.upload()
        self.assertEqual(bill.krafikov_approval_state, 'to_approve')
        self.assertEqual(bill.krafikov_check_id.kind, 'checks')

    def test_values_of_a_person_are_kept(self):
        self.script(self.steps())
        bill = self.upload()
        bill.invoice_line_ids = [(0, 0, {'name': "By hand", 'price_unit': 10, 'tax_ids': []})]
        self.process()
        self.assertEqual(bill.invoice_line_ids.name, "By hand")
        self.assertIn('TOTAL_MISMATCH', self.codes(bill))
        self.assertIn("by a person", bill.krafikov_check_id.note)

    def test_read_again(self):
        bill = self.read_bill()
        first = bill.sudo().krafikov_check_id
        self.script(self.steps(invoice_number='INV-101'))
        bill.action_reload_imported_data()
        self.assertEqual(bill.krafikov_check_state, 'queued')
        self.process()
        self.assertEqual(bill.ref, 'INV-101')
        self.assertNotEqual(bill.sudo().krafikov_check_id, first)
        self.assertEqual(self.codes(bill), [])

    def test_bill_cannot_be_posted_while_it_is_read(self):
        self.script(self.steps())
        bill = self.upload()
        bill.invoice_line_ids = [Command.create({'name': "x", 'price_unit': 1})]
        with self.assertRaises(UserError):
            self.approve(bill)
        with self.assertRaises(UserError):
            bill.action_post()
        with self.assertRaises(UserError):
            bill.action_reload_imported_data()
