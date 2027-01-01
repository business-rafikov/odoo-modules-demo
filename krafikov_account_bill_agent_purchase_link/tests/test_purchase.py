from odoo.tests import tagged

from odoo.addons.krafikov_account_bill_agent.tests.common import BillAgentCommon
from odoo.addons.krafikov_account_bill_check_purchase_link.tests.common import PurchaseCommon


@tagged('post_install', '-at_install')
class TestAgentPurchase(PurchaseCommon, BillAgentCommon):

    def test_matching_order_is_linked(self):
        bill = self.read_bill(purchase_order_reference=self.order.name)
        self.assertEqual(bill.invoice_line_ids.purchase_line_id.order_id, self.order)
        self.assertEqual(bill.amount_total, 363)
        self.assertEqual(self.codes(bill), [])

    def test_agent_can_list_orders(self):
        steps = self.steps(purchase_order_reference=self.order.name)
        steps.insert(1, self.call('search_purchase_orders', vendor_id=self.vendor.id))
        bill = self.read_bill(steps)
        self.assertFalse(any(call['error'] for call in bill.sudo().krafikov_check_id.tool_log))
        self.assertEqual(bill.invoice_line_ids.purchase_line_id.order_id, self.order)
