from odoo import Command

from odoo.addons.krafikov_account_bill_check.tests.common import BillCheckCommon


class PurchaseCommon(BillCheckCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.paper = cls.env['product.product'].create({
            'name': "Paper", 'type': 'service', 'purchase_method': 'purchase', 'standard_price': 50,
        })
        cls.order = cls.create_order()

    @classmethod
    def create_order(cls, **values):
        order = cls.env['purchase.order'].create({
            'partner_id': cls.vendor.id,
            'order_line': [Command.create({
                'product_id': cls.paper.id, 'product_qty': 6, 'price_unit': 50, 'tax_ids': [Command.set(cls.tax.ids)],
            })],
            **values,
        })
        order.button_confirm()
        return order
