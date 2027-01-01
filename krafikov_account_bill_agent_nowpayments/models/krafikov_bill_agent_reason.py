from odoo import api, fields, models


class KrafikovBillAgentReason(models.TransientModel):
    _inherit = 'krafikov.bill.agent.reason'

    payout_anomaly_id = fields.Many2one('krafikov.stablecoin.payout.anomaly', readonly=True)
    message = fields.Text(related=None, compute='_compute_message')

    @api.depends('anomaly_id', 'payout_anomaly_id')
    def _compute_message(self):
        for wizard in self:
            wizard.message = wizard.anomaly_id.message or wizard.payout_anomaly_id.message

    def action_confirm(self):
        self.ensure_one()
        if self.payout_anomaly_id:
            self.payout_anomaly_id._override(self.reason)
            return {'type': 'ir.actions.act_window_close'}
        return super().action_confirm()
