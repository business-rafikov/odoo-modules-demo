from odoo import Command
from odoo.tests import tagged

from .common import PurchaseCommon


@tagged('post_install', '-at_install')
class TestPurchase(PurchaseCommon):

    def read_bill(self, **values):
        """Link the order like Odoo's own import does."""
        bill = super().read_bill(**values)
        bill.sudo().with_context(krafikov_skip_refresh=True)._find_and_set_purchase_orders(
            [values.get('purchase_order_reference') or ''], bill.partner_id.id, bill.amount_total,
        )
        bill._krafikov_refresh_checks()
        return bill

    def evidence(self, bill):
        return str(self.anomalies(bill).filtered(lambda anomaly: anomaly.code == 'PO_MISMATCH').evidence)

    def test_matching_order_is_linked(self):
        bill = self.read_bill(purchase_order_reference=self.order.name)
        self.assertEqual(bill.invoice_line_ids.purchase_line_id.order_id, self.order)
        self.assertEqual(bill.amount_total, 363)
        self.assertEqual(self.codes(bill), [])
        self.approve(bill)
        bill.action_post()
        self.assertEqual(self.order.order_line.qty_invoiced, 6)

    def test_different_amount(self):
        self.order.order_line.price_unit = 40
        bill = self.read_bill(purchase_order_reference=self.order.name)
        self.assertEqual(self.codes(bill), ['PO_MISMATCH'])
        self.assertIn('290.40', self.evidence(bill))
        self.assertEqual(bill.amount_total, 363, "The bill shows what the document says")

    def test_order_already_billed(self):
        first = self.read_bill(purchase_order_reference=self.order.name)
        self.approve(first)
        first.action_post()
        bill = self.read_bill(
            content=self.make_pdf('2'), invoice_number='2', purchase_order_reference=self.order.name,
        )
        self.assertIn('PO_MISMATCH', self.codes(bill))

    def test_unknown_order(self):
        self.order.button_cancel()
        self.assertEqual(self.codes(self.read_bill(purchase_order_reference='P99999')), ['PO_MISMATCH'])

    def test_changed_price_and_quantity(self):
        bill = self.read_bill(purchase_order_reference=self.order.name)
        line = bill.invoice_line_ids.filtered('purchase_line_id')
        bill.write({'invoice_line_ids': [Command.update(line.id, {'price_unit': 55, 'quantity': 7})]})
        self.assertIn('PO_MISMATCH', self.codes(bill))
        self.assertIn('unit price', self.evidence(bill))
        self.assertIn('billed in total', self.evidence(bill))

    def test_not_received(self):
        self.paper.purchase_method = 'receive'
        order = self.create_order()
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.vendor.id, 'invoice_date': self.today, 'ref': 'R-1',
            'invoice_line_ids': [Command.create({
                'product_id': self.paper.id, 'quantity': 6, 'price_unit': 50, 'purchase_line_id': order.order_line.id,
            })],
        })
        findings = self.env['krafikov.bill.rules']._evaluate(bill, {})
        self.assertIn('quantity received', str([f for f in findings if f['code'] == 'PO_MISMATCH']))

    def test_without_an_order(self):
        self.order.button_cancel()
        self.assertEqual(self.codes(self.read_bill()), [])

    def test_relinking_ends_the_approval(self):
        bill = self.read_bill(purchase_order_reference=self.order.name)
        self.approve(bill)
        line = bill.invoice_line_ids.filtered('purchase_line_id')
        bill.write({'invoice_line_ids': [Command.update(line.id, {'purchase_line_id': False})]})
        self.assertEqual(bill.krafikov_approval_state, 'to_approve')
