from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import BillCheckCommon


@tagged('post_install', '-at_install')
class TestScope(BillCheckCommon):
    """Which bills are checked, without any agent."""

    def draft(self, **values):
        return self.env['account.move'].with_user(self.clerk).create({
            'move_type': 'in_invoice', 'partner_id': self.vendor.id, 'invoice_date': self.today, 'ref': 'H-1',
            'invoice_line_ids': [Command.create({'name': "Paper", 'price_unit': 100, 'tax_ids': []})],
            **values,
        })

    def test_check_on_request(self):
        earlier = self.posted_bill(ref='H 1')
        bill = self.draft()
        self.assertFalse(bill.krafikov_approval_state)
        bill.action_krafikov_check()
        self.assertEqual(bill.krafikov_approval_state, 'to_approve')
        self.assertEqual(self.codes(bill), ['DUPLICATE'])
        self.assertIn(earlier.name, str(self.anomalies(bill).evidence))
        self.assertEqual(bill.sudo().activity_ids.user_id, self.approver)
        with self.assertRaises(UserError):
            bill.action_post()
        with self.assertRaises(UserError):
            bill.action_krafikov_check()
        with self.assertRaises(UserError):
            earlier.with_user(self.clerk).action_krafikov_check()
        self.anomalies(bill).with_user(self.approver)._override("Another delivery")
        self.approve(bill)
        bill.action_post()
        self.assertEqual(bill.state, 'posted')

    def test_all_new_bills(self):
        before = self.draft()
        self.company.krafikov_bill_check_scope = 'all'
        for move_type in ('in_invoice', 'in_refund', 'in_receipt'):
            bill = self.draft(move_type=move_type, ref=move_type)
            self.assertEqual(bill.krafikov_approval_state, 'to_approve')
            self.assertEqual(len(self.env['krafikov.bill.check'].search([('move_id', '=', bill.id)])), 1)
            with self.assertRaises(UserError):
                bill.action_post()
        self.assertEqual(len(self.env['krafikov.bill.check'].search([('move_id', '=', bill.copy().id)])), 1)
        self.assertFalse(before.krafikov_approval_state)
        invoice = self.env['account.move'].create({'move_type': 'out_invoice', 'partner_id': self.vendor.id})
        self.assertFalse(invoice.krafikov_approval_state)

    def test_same_file_by_hand(self):
        """The same file is found without an agent too."""
        bills = self.draft(ref='F-1') | self.draft(ref='F-2', invoice_date='2026-01-05')
        for bill in bills:
            self.env['ir.attachment'].create({
                'name': 'scan.pdf', 'raw': self.make_pdf('same'), 'mimetype': 'application/pdf',
                'res_model': 'account.move', 'res_id': bill.id,
            })._post_add_create()
        bill = bills[1]
        self.assertTrue(bill.message_main_attachment_id)
        bill.action_krafikov_check()
        self.assertIn('DUPLICATE', self.codes(bill))

    def test_settings(self):
        view = self.env['res.config.settings'].get_view(self.env.ref('base.res_config_settings_view_form').id)
        self.assertIn('krafikov_bill_check_scope', view['arch'])
