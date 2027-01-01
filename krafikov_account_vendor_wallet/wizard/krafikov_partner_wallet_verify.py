from odoo import fields, models


class KrafikovPartnerWalletVerify(models.TransientModel):
    _name = 'krafikov.partner.wallet.verify'
    _description = "Verify a Vendor Wallet"

    wallet_id = fields.Many2one('krafikov.partner.wallet', required=True, readonly=True)
    partner_id = fields.Many2one(related='wallet_id.partner_id')
    network = fields.Selection(related='wallet_id.network')
    address = fields.Char(
        string="Address from the Vendor", required=True,
        help="Not copied from the invoice or from this screen, but as the vendor gave it to you over another channel.",
    )
    note = fields.Char(string="How It Was Confirmed", required=True)

    def action_confirm(self):
        self.ensure_one()
        self.wallet_id._verify(self.address, self.note)
        return {'type': 'ir.actions.act_window_close'}
