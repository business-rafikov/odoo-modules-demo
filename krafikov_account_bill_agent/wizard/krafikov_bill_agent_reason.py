from odoo import fields, models
from odoo.exceptions import UserError


class KrafikovBillAgentReason(models.TransientModel):
    _name = 'krafikov.bill.agent.reason'
    _description = "Reason of a Bill Approver"

    anomaly_id = fields.Many2one('krafikov.bill.agent.anomaly', readonly=True)
    move_id = fields.Many2one('account.move', readonly=True)
    message = fields.Text(related='anomaly_id.message')
    reason = fields.Text(required=True)

    def action_confirm(self):
        self.ensure_one()
        if self.anomaly_id:
            self.anomaly_id._override(self.reason)
        elif self.move_id:
            self.move_id._krafikov_reject(self.reason)
        else:
            raise UserError(self.env._("Nothing is selected."))
        return {'type': 'ir.actions.act_window_close'}
