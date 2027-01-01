from odoo import api, fields, models


class KrafikovStablecoinPayoutPrepare(models.TransientModel):
    _inherit = 'krafikov.stablecoin.payout.prepare'

    read_wallets = fields.Text(string="Read by the Bill Agent", compute='_compute_read_wallets')

    @api.depends('move_id')
    def _compute_read_wallets(self):
        for wizard in self:
            proposal = wizard.move_id.sudo().krafikov_check_id.proposal or {}
            wizard.read_wallets = '\n'.join(
                ' '.join(filter(None, [wallet['address'], wallet['network'], wallet['memo']]))
                for wallet in proposal.get('vendor_wallets') or []
            )
