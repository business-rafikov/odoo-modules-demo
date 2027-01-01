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
    krafikov_company_currency_id = fields.Many2one(related='company_id.currency_id', string="Currency of the Limits")
    krafikov_flag_info = fields.Selection(related='company_id.krafikov_flag_info', readonly=False)
    krafikov_flag_warning = fields.Selection(related='company_id.krafikov_flag_warning', readonly=False)
    krafikov_flag_blocking = fields.Selection(related='company_id.krafikov_flag_blocking', readonly=False)
    krafikov_flag_count = fields.Integer(related='company_id.krafikov_flag_count', readonly=False)
    krafikov_flag_amount = fields.Monetary(
        related='company_id.krafikov_flag_amount', readonly=False, currency_field='krafikov_company_currency_id',
    )
    krafikov_flag_amount_always = fields.Monetary(
        related='company_id.krafikov_flag_amount_always', readonly=False, currency_field='krafikov_company_currency_id',
    )
