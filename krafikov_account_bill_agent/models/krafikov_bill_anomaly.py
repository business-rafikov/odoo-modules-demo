from odoo import fields, models


class KrafikovBillAnomaly(models.Model):
    _inherit = 'krafikov.bill.anomaly'

    source = fields.Selection(selection_add=[('ai', "AI")], ondelete={'ai': 'cascade'})
    code = fields.Selection(
        selection_add=[('LOW_CONFIDENCE', "Uncertain reading"), ('AI_OBSERVATION', "Remark of the AI")],
        ondelete={'LOW_CONFIDENCE': 'cascade', 'AI_OBSERVATION': 'cascade'},
    )
