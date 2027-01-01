from odoo.tests import HttpCase, tagged

from .common import BillAgentCommon


@tagged('post_install', '-at_install')
class TestTour(BillAgentCommon, HttpCase):

    def test_from_upload_to_posted_bill(self):
        bill = self.read_bill(total='400.00')
        self.start_tour(
            f'/odoo/action-account.action_move_in_invoice/{bill.id}', 'krafikov_bill_agent_approval', login='approver',
        )
        self.assertEqual(bill.state, 'posted')
        self.assertEqual(bill.sudo().krafikov_approved_by_id, self.approver)
        self.assertEqual(self.anomalies(bill, 'overridden').reason, "Agreed with the vendor")
