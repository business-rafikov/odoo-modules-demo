from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class KrafikovStablecoinPayoutAnomaly(models.Model):
    _name = 'krafikov.stablecoin.payout.anomaly'
    _inherit = 'krafikov.bill.agent.finding'
    _description = "Payout Anomaly"
    _order = 'payout_id desc, severity_order desc, id'
    _rec_name = 'code'
    _parent_field = 'payout_id'

    payout_id = fields.Many2one(
        'krafikov.stablecoin.payout', required=True, readonly=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(related='payout_id.company_id', store=True, index=True)
    payout_state = fields.Selection(related='payout_id.state', string="Payout Status")
    code = fields.Selection(
        selection=[
            ('WALLET_NEW', "New wallet"),
            ('WALLET_CHANGED', "Wallet changed since the last payment"),
            ('WALLET_DIFFERS', "Wallet differs from the invoice"),
            ('WALLET_NOT_PRINTED', "No wallet on the invoice"),
            ('WALLET_SHARED', "Wallet of several vendors"),
            ('DUPLICATE_PAID', "Possibly paid already"),
            ('RATE_UNUSUAL', "Unusual exchange rate"),
        ],
        string="Type", required=True, readonly=True,
    )
    evidence_text = fields.Text(string="Details", compute='_compute_evidence_text')

    @api.depends('evidence')
    def _compute_evidence_text(self):
        for anomaly in self:
            lines = []
            for entry in anomaly.evidence or []:
                parts = [
                    entry['expected'] and self.env._("expected %s", entry['expected']),
                    entry['found'] and self.env._("found %s", entry['found']),
                ]
                lines.append(f"{entry['label']}: {', '.join(filter(None, parts))}")
            anomaly.evidence_text = '\n'.join(lines)

    def action_override(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Accept Anomaly"),
            'res_model': 'krafikov.bill.agent.reason',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_payout_anomaly_id': self.id},
        }

    def _override(self, reason):
        """Accept a blocking anomaly. Only a payout approver can do this, and only with a reason."""
        self.ensure_one()
        payout = self.payout_id
        payout._check_approver()
        reason = (reason or '').strip()
        if not reason:
            raise UserError(self.env._("Write why this anomaly is acceptable."))
        anomaly = self.sudo()
        if anomaly.state != 'open' or anomaly.severity != 'blocking' or payout.state not in ('to_approve', 'code'):
            raise UserError(self.env._("This anomaly is no longer open. Reload the page."))
        anomaly.write({
            'state': 'overridden',
            'reason': reason,
            'resolved_by_id': self.env.uid,
            'resolved_on': fields.Datetime.now(),
        })
        payout._log(self.env._(
            "Accepted the anomaly \"%(anomaly)s\": %(message)s Reason: %(reason)s",
            anomaly=dict(self._fields['code']._description_selection(self.env))[anomaly.code],
            message=anomaly.message, reason=reason,
        ))

    @api.model
    def _check_superuser(self):
        if not self.env.su:
            raise AccessError(self.env._("Anomalies can only be changed with the buttons."))

    def write(self, vals):
        self._check_superuser()
        return super().write(vals)
