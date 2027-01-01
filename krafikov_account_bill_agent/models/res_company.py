from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    krafikov_bill_agent_enabled = fields.Boolean(string="Bill Agent", default=True)
