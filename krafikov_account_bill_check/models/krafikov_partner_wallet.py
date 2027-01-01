from odoo import models

MAX_REFRESHED_BILLS = 100


class KrafikovPartnerWallet(models.Model):
    _inherit = 'krafikov.partner.wallet'

    def _on_verified(self):
        """Check the waiting bills of the vendor again."""
        super()._on_verified()
        self.env['account.move'].sudo().search([
            ('commercial_partner_id', 'in', self.partner_id.ids),
            ('krafikov_approval_state', '!=', False),
            ('state', '=', 'draft'),
            ('krafikov_check_id.state', 'not in', ('queued', 'running')),
        ], limit=MAX_REFRESHED_BILLS)._krafikov_refresh_checks()
