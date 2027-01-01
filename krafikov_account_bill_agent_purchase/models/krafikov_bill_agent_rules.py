from odoo import api, models

from odoo.addons.krafikov_account_bill_agent.lib.matching import normalize_code


class KrafikovBillAgentRules(models.AbstractModel):
    _inherit = 'krafikov.bill.agent.rules'

    @api.model
    def _get_checks(self):
        return [*super()._get_checks(), self._check_purchase_order]

    def _check_purchase_order(self, move, proposal):
        if move.move_type != 'in_invoice' or not move.commercial_partner_id:
            return []
        reference = normalize_code(proposal.get('purchase_order_reference'))
        linked = move.invoice_line_ids.purchase_line_id.order_id
        vendor_orders = self.env['purchase.order'].sudo().search([
            ('partner_id', 'child_of', move.commercial_partner_id.id),
            ('company_id', '=', move.company_id.id),
            ('state', '=', 'purchase'),
        ]) if reference else linked
        referenced = vendor_orders.filtered(
            lambda order: reference and reference in (normalize_code(order.name), normalize_code(order.partner_ref)),
        )
        if not linked and not reference:
            return []
        differences = [
            *self._compare_linked_lines(move),
            *self._compare_referenced_orders(move, referenced - linked),
        ]
        if reference and not referenced:
            differences.append((self.env._("Purchase order"), self.env._("An open order of this vendor"), reference))
        if not differences:
            return []
        return [self._finding(
            'PO_MISMATCH', 'warning', [(linked | referenced).ids, [str(value) for value in differences]],
            self.env._("The bill does not agree with the purchase order."),
            *differences,
        )]

    def _compare_linked_lines(self, move):
        currency = move.currency_id
        for line in move.invoice_line_ids.filtered(lambda line: line.display_type == 'product'):
            ordered = line.purchase_line_id
            if not ordered:
                if move.invoice_line_ids.purchase_line_id:
                    yield (self.env._("Not ordered"), '', line.name)
                continue
            label = ordered.product_id.display_name or ordered.name
            if ordered.currency_id != currency:
                yield (self.env._("%s: currency", label), ordered.currency_id.name, currency.name)
                continue
            expected = ordered.uom_id._compute_price(
                ordered.price_unit * (1 - ordered.discount / 100), line.product_uom_id or ordered.uom_id,
            )
            price = line.price_unit * (1 - line.discount / 100)
            if currency.compare_amounts(price, expected):
                yield (self.env._("%s: unit price", label), currency.format(expected), currency.format(price))
        for ordered in move.invoice_line_ids.purchase_line_id:
            label = ordered.product_id.display_name or ordered.name
            # The billed quantity includes this bill.
            if ordered.uom_id.compare(ordered.qty_invoiced, ordered.product_qty) > 0:
                yield (self.env._("%s: quantity billed in total", label), ordered.product_qty, ordered.qty_invoiced)
            elif (
                ordered.product_id.purchase_method == 'receive'
                and ordered.uom_id.compare(ordered.qty_invoiced, ordered.qty_received) > 0
            ):
                yield (self.env._("%s: quantity received", label), ordered.qty_received, ordered.qty_invoiced)

    def _compare_referenced_orders(self, move, orders):
        """Orders that the document names but that Odoo did not link, because the amounts differ."""
        for order in orders:
            remaining = sum(
                line.price_total * max(1 - line.qty_invoiced / line.product_qty, 0)
                for line in order.order_line if line.product_qty
            )
            yield (
                self.env._("%s: amount not billed yet", order.name),
                order.currency_id.format(remaining),
                move.currency_id.format(move.amount_total),
            )
