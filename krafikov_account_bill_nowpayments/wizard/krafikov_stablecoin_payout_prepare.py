from odoo import api, fields, models

from odoo.addons.krafikov_account_vendor_wallet.lib.wallets import NETWORKS


class KrafikovStablecoinPayoutPrepare(models.TransientModel):
    _name = 'krafikov.stablecoin.payout.prepare'
    _description = "Prepare a Stablecoin Payout"

    move_id = fields.Many2one('account.move', string="Bill", required=True, readonly=True)
    partner_id = fields.Many2one(related='move_id.commercial_partner_id', string="Vendor")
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

    read_wallets = fields.Text(string="Read on the Invoice", compute='_compute_read_wallets')
    printed_address = fields.Char(
        string="Wallet on the Invoice",
        help="Copy the address from the invoice itself. Odoo compares it with the verified wallet. Without it, the "
             "approver is told to compare by hand.",
    )
    printed_network = fields.Selection(
        selection=[(code, label) for code, (label, _format) in NETWORKS.items()], string="Network on the Invoice",
    )
    printed_memo = fields.Char(string="Memo on the Invoice")

    @api.depends('move_id')
    def _compute_read_wallets(self):
        for wizard in self:
            wizard.read_wallets = '\n'.join(
                ' '.join(filter(None, [wallet['address'], wallet['network'], wallet['memo']]))
                for wallet in wizard.move_id._krafikov_get_read_wallets()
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
        payout = self.env['krafikov.stablecoin.payout']._prepare(self.move_id, self.wallet_id, self.coin_id, {
            'address': self.printed_address, 'network': self.printed_network, 'memo': self.printed_memo,
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': payout._name,
            'res_id': payout.id,
            'views': [(False, 'form')],
        }
