from odoo import fields, models


class KrafikovBillAnomaly(models.Model):
    _inherit = 'krafikov.bill.anomaly'

    code = fields.Selection(
        selection_add=[('PO_MISMATCH', "Purchase order"), ('AMOUNT_UNUSUAL',)], ondelete={'PO_MISMATCH': 'cascade'},
    )
