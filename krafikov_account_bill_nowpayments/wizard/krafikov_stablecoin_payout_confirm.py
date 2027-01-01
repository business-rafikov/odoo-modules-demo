from odoo import fields, models


class KrafikovStablecoinPayoutConfirm(models.TransientModel):
    _name = 'krafikov.stablecoin.payout.confirm'
    _description = "Confirm a Stablecoin Payout"

    payout_id = fields.Many2one('krafikov.stablecoin.payout', required=True, readonly=True)
    partner_id = fields.Many2one(related='payout_id.partner_id')
    address = fields.Char(related='payout_id.address')
    coin_id = fields.Many2one(related='payout_id.coin_id')
    coin_amount = fields.Float(related='payout_id.coin_amount')
    simulated = fields.Boolean(related='payout_id.simulated')
    code = fields.Char(string="Code", size=10, help="From the authenticator app or the email of NOWPayments.")

    def action_confirm(self):
        self.ensure_one()
        code = self.code
        # The code is needed once and is not kept.
        self.code = False
        return self.payout_id._confirm(code)
