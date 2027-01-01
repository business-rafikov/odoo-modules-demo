from odoo import api, fields, models


class KrafikovStablecoinPayoutPrepare(models.TransientModel):
    _name = 'krafikov.stablecoin.payout.prepare'
    _description = "Prepare a Stablecoin Payout"

    move_id = fields.Many2one('account.move', required=True, readonly=True)
    partner_id = fields.Many2one(related='move_id.commercial_partner_id')
    currency_id = fields.Many2one(related='move_id.currency_id')
    amount = fields.Monetary(related='move_id.amount_residual')
    mode = fields.Selection(related='move_id.company_id.krafikov_nowpayments_mode')
    wallet_id = fields.Many2one(
        'krafikov.partner.wallet', string="Verified Wallet", required=True,
        compute='_compute_wallet_id', store=True, readonly=False,
        domain="[('partner_id', '=', partner_id), ('verified', '=', True)]",
    )
    network = fields.Selection(related='wallet_id.network')
    coin_id = fields.Many2one(
        'krafikov.stablecoin', string="Coin", required=True,
        compute='_compute_coin_id', store=True, readonly=False, domain="[('network', '=', network)]",
    )

    @api.depends('move_id')
    def _compute_wallet_id(self):
        for wizard in self:
            wallets = self.env['krafikov.partner.wallet'].search([
                ('partner_id', '=', wizard.partner_id.id), ('verified', '=', True),
            ])
            # With several wallets, a person must choose.
            wizard.wallet_id = wallets if len(wallets) == 1 else False

    @api.depends('wallet_id')
    def _compute_coin_id(self):
        for wizard in self:
            if wizard.coin_id.network != wizard.wallet_id.network:
                wizard.coin_id = self.env['krafikov.stablecoin'].search([('network', '=', wizard.wallet_id.network)], limit=1)

    def action_prepare(self):
        self.ensure_one()
        payout = self.env['krafikov.stablecoin.payout']._prepare(self.move_id, self.wallet_id, self.coin_id)
        return {
            'type': 'ir.actions.act_window',
            'res_model': payout._name,
            'res_id': payout.id,
            'views': [(False, 'form')],
        }
