from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    krafikov_bill_agent_enabled = fields.Boolean(related='company_id.krafikov_bill_agent_enabled', readonly=False)
    krafikov_read_twice = fields.Boolean(related='company_id.krafikov_read_twice', readonly=False)
