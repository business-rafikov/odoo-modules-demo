from odoo import fields, models
from odoo.exceptions import AccessError, UserError


class KrafikovBillAgentAnomaly(models.Model):
    _name = 'krafikov.bill.agent.anomaly'
    _inherit = 'krafikov.bill.agent.finding'
    _description = "Vendor Bill Anomaly"
    _order = 'move_id desc, run_id desc, severity_order desc, id'
    _rec_name = 'code'
    _parent_field = 'run_id'

    run_id = fields.Many2one('krafikov.bill.agent.run', required=True, readonly=True, index=True, ondelete='cascade')
    move_id = fields.Many2one(related='run_id.move_id', store=True, index=True)
    company_id = fields.Many2one(related='run_id.company_id', store=True, index=True)
    code = fields.Selection(
        selection=[
            ('DUPLICATE', "Possible duplicate"),
            ('BANK_CHANGED', "Bank account not verified"),
            ('WALLET_CHANGED', "Wallet address not verified"),
            ('WALLET_INVALID', "Wallet address not valid"),
            ('TOTAL_MISMATCH', "Totals do not match"),
            ('VENDOR_UNKNOWN', "Vendor not confirmed"),
            ('VAT_MISMATCH', "VAT number"),
            ('AMOUNT_UNUSUAL', "Unusual amount"),
            ('DATE_SUSPICIOUS', "Suspicious date"),
            ('LOW_CONFIDENCE', "Uncertain reading"),
            ('AI_OBSERVATION', "Remark of the AI"),
        ],
        string="Type",
        required=True,
        readonly=True,
    )

    def action_override(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Accept Anomaly"),
            'res_model': 'krafikov.bill.agent.reason',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_anomaly_id': self.id},
        }

    def _override(self, reason):
        """Accept a blocking anomaly. Only an approver can do this, and only with a reason."""
        self.ensure_one()
        self.move_id.check_access('write')
        if not self.move_id._krafikov_user_can_approve():
            raise AccessError(self.env._("Only a bill approver can accept an anomaly."))
        self.move_id._krafikov_check_separate_approver()
        reason = (reason or '').strip()
        if not reason:
            raise UserError(self.env._("Write why this anomaly is acceptable."))
        anomaly = self.sudo()
        if anomaly.state != 'open' or anomaly.severity != 'blocking' or anomaly.run_id != anomaly.move_id.krafikov_run_id \
                or anomaly.move_id.state != 'draft':
            raise UserError(self.env._("This anomaly is no longer open. Reload the page."))
        anomaly.write({
            'state': 'overridden',
            'reason': reason,
            'resolved_by_id': self.env.uid,
            'resolved_on': fields.Datetime.now(),
        })
        anomaly.move_id._krafikov_update_severity()
        self.move_id.message_post(body=self.env._(
            "Accepted the anomaly \"%(anomaly)s\": %(message)s Reason: %(reason)s",
            anomaly=dict(self._fields['code']._description_selection(self.env))[anomaly.code],
            message=anomaly.message,
            reason=reason,
        ))
