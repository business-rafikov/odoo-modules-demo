from odoo import fields, models


class KrafikovStablecoinPayoutReason(models.TransientModel):
    _name = 'krafikov.stablecoin.payout.reason'
    _description = "Reason of a Payout Approver"

    anomaly_id = fields.Many2one('krafikov.stablecoin.payout.anomaly', required=True, readonly=True)
    message = fields.Text(related='anomaly_id.message')
    reason = fields.Text(required=True)

    def action_confirm(self):
        self.ensure_one()
        self.anomaly_id._override(self.reason)
        return {'type': 'ir.actions.act_window_close'}
