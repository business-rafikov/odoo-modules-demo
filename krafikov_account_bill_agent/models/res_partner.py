from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    krafikov_wallet_ids = fields.One2many(
        'krafikov.partner.wallet', 'partner_id', string="Wallets",
        groups='account.group_account_readonly,account.group_account_invoice',
    )
