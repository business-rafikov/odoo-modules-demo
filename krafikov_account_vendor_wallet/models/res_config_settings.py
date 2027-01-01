from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    krafikov_company_currency_id = fields.Many2one(related='company_id.currency_id', string="Currency of the Limits")
    krafikov_wallet_separate_verifier = fields.Boolean(
        related='company_id.krafikov_wallet_separate_verifier', readonly=False,
    )
