from odoo import models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.krafikov_ai_model_connector.providers import Tool


class KrafikovBillAgentRun(models.Model):
    _inherit = 'krafikov.bill.agent.run'

    def _get_tools(self):
        tools = super()._get_tools()
        tools['search_purchase_orders'] = (Tool(
            'search_purchase_orders',
            "List the open purchase orders of a vendor, to find the order that the invoice belongs to. Hand in its "
            "number as purchase_order_reference only if the invoice prints it or the lines clearly match.",
            {
                'type': 'object',
                'properties': {'vendor_id': {'type': 'integer', 'description': "ID from search_vendor."}},
                'required': ['vendor_id'],
                'additionalProperties': False,
            },
        ), '_tool_search_purchase_orders')
        return tools

    def _tool_search_purchase_orders(self, session, arguments):
        vendor_id = arguments.get('vendor_id')
        if vendor_id not in session.vendors:
            raise UserError(self.env._("Use an ID from search_vendor."))
        orders = self.env['purchase.order'].search(
            Domain('partner_id', 'child_of', vendor_id) & Domain('company_id', '=', self.company_id.id)
            & Domain('state', '=', 'purchase') & Domain('invoice_status', '!=', 'invoiced'),
            order='date_order desc', limit=10,
        )
        return [{
            'number': order.name,
            'vendor_reference': order.partner_ref or '',
            'date': order.date_order.date(),
            'total': order.amount_total,
            'currency': order.currency_id.name,
            'lines': [{
                'description': line.name or '',
                'ordered': line.product_qty,
                'billed': line.qty_invoiced,
                'unit_price': line.price_unit,
            } for line in order.order_line if not line.display_type][:30],
        } for order in orders]

    def _apply(self, move, proposal):
        vendor = super()._apply(move, proposal)
        reference = proposal['purchase_order_reference']
        if move.move_type == 'in_invoice' and move.partner_id:
            # Odoo's own matching for electronic invoices. It links orders only if amounts or prices agree, so it
            # does not hide differences.
            self._get_user_env()['account.move'].browse(move.id).with_context(
                krafikov_skip_refresh=True, skip_is_manually_modified=True,
            )._find_and_set_purchase_orders(
                [reference] if reference else [], move.partner_id.id, move.amount_total,
            )
        return vendor
