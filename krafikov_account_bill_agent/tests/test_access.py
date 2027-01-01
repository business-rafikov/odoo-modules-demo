from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import BillAgentCommon


@tagged('post_install', '-at_install')
class TestAccess(BillAgentCommon):

    def test_reading(self):
        bill = self.read_bill(total='400.00')
        run = bill.sudo().krafikov_run_id
        auditor = new_test_user(self.env, 'auditor', 'account.group_account_readonly', company_id=self.company.id)
        employee = new_test_user(self.env, 'employee', 'base.group_user', company_id=self.company.id)
        for user in (self.clerk, self.approver, auditor):
            self.assertEqual(run.with_user(user).state, 'done')
            self.assertEqual(run.anomaly_ids.with_user(user).code, 'TOTAL_MISMATCH')
            panel = bill.with_user(user).krafikov_panel
            self.assertEqual(panel['blocking_count'], 1)
            self.assertEqual(panel['can_accept'], user == self.approver)
        for record in (run, run.anomaly_ids):
            with self.assertRaises(AccessError):
                record.with_user(employee).read(['state'])
            for user in (self.clerk, self.approver):
                with self.assertRaises(AccessError):
                    record.with_user(user).write({'state': 'open'})
        with self.assertRaises(AccessError):
            self.env['krafikov.bill.agent.reason'].with_user(self.clerk).create({'reason': "x"})

    def test_vendor_portal_sees_nothing_of_the_agent(self):
        bill = self.read_bill()
        portal = new_test_user(self.env, 'vendor_portal', 'base.group_portal', company_id=self.company.id)
        portal.partner_id.parent_id = self.vendor
        bill.sudo().message_subscribe(portal.partner_id.ids)
        names = [name for name in self.env['account.move']._fields if name.startswith('krafikov_')]
        self.assertTrue(names)
        self.assertFalse(set(names) & set(self.env['account.move'].with_user(portal).fields_get()))
        self.assertFalse(bill.sudo().message_ids.filtered(
            lambda message: 'bill agent' in (message.body or '') and not message.is_internal and not message.subtype_id.internal
            and message.subtype_id != self.env.ref('mail.mt_note'),
        ))

    def test_other_company(self):
        bill = self.read_bill()
        other = self.setup_other_company()['company']
        stranger = new_test_user(
            self.env, 'stranger', 'krafikov_account_bill_agent.group_bill_approver', company_id=other.id,
            company_ids=[(6, 0, other.ids)],
        )
        self.assertFalse(self.env['krafikov.bill.agent.run'].with_user(stranger).search([('move_id', '=', bill.id)]))
        with self.assertRaises(AccessError):
            bill.with_user(stranger).action_krafikov_approve()
        self.assertFalse(other._krafikov_get_bill_approver() == self.approver)

    def test_connection_is_hidden(self):
        run = self.read_bill().sudo().krafikov_run_id
        with self.assertRaises(AccessError):
            run.with_user(self.approver).read(['connection_id'])
