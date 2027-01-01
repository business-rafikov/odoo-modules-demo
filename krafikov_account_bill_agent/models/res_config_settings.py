from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    krafikov_bill_agent_enabled = fields.Boolean(related='company_id.krafikov_bill_agent_enabled', readonly=False)
    krafikov_bill_approver_id = fields.Many2one(related='company_id.krafikov_bill_approver_id', readonly=False)
    krafikov_bill_separate_approver = fields.Boolean(
        related='company_id.krafikov_bill_separate_approver', readonly=False,
    )
    krafikov_bill_cover_einvoices = fields.Boolean(
        related='company_id.krafikov_bill_cover_einvoices', readonly=False,
    )
