from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    krafikov_wallet_separate_verifier = fields.Boolean(
        string="Separate Wallet Verifier", default=True,
        help="The person who entered a wallet cannot verify it.",
    )
