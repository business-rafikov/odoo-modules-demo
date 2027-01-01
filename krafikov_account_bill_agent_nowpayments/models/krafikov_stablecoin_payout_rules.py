from odoo import models


class KrafikovStablecoinPayoutRules(models.AbstractModel):
    _inherit = 'krafikov.stablecoin.payout.rules'

    def _get_printed_wallets(self, payout):
        """Add what the bill agent read on the invoice."""
        read = (payout.move_id.sudo().krafikov_check_id.proposal or {}).get('vendor_wallets') or []
        return [*super()._get_printed_wallets(payout), read]
