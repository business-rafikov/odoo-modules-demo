from odoo import api, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _krafikov_get_fingerprint_values(self):
        """An approval also covers the order lines that the bill is booked against."""
        return {
            **super()._krafikov_get_fingerprint_values(),
            'purchase_lines': sorted(self.invoice_line_ids.purchase_line_id.ids),
        }

    @api.depends('invoice_line_ids.purchase_line_id')
    def _compute_krafikov_fingerprint(self):
        super()._compute_krafikov_fingerprint()
