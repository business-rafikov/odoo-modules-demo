from odoo import fields, models


class KrafikovBillAgentAnomaly(models.Model):
    _inherit = 'krafikov.bill.agent.anomaly'

    code = fields.Selection(
        selection_add=[('PO_MISMATCH', "Purchase order"), ('AMOUNT_UNUSUAL',)], ondelete={'PO_MISMATCH': 'cascade'},
    )
