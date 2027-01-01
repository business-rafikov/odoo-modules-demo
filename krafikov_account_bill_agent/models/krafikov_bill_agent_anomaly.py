import hashlib
import json

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

SEVERITIES = [('info', "Information"), ('warning', "Warning"), ('blocking', "Blocking")]
SEVERITY_ORDER = {severity: index for index, (severity, _label) in enumerate(SEVERITIES)}


class KrafikovBillAgentAnomaly(models.Model):
    _name = 'krafikov.bill.agent.anomaly'
    _description = "Vendor Bill Anomaly"
    _order = 'move_id desc, run_id desc, severity_order desc, id'
    _rec_name = 'code'

    run_id = fields.Many2one('krafikov.bill.agent.run', required=True, readonly=True, index=True, ondelete='cascade')
    move_id = fields.Many2one(related='run_id.move_id', store=True, index=True)
    company_id = fields.Many2one(related='run_id.company_id', store=True, index=True)
    code = fields.Selection(
        selection=[
            ('DUPLICATE', "Possible duplicate"),
            ('BANK_CHANGED', "Bank account not verified"),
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
    severity = fields.Selection(SEVERITIES, required=True, readonly=True)
    severity_order = fields.Integer(compute='_compute_severity_order', store=True)
    source = fields.Selection([('rule', "Check"), ('ai', "AI")], required=True, readonly=True, default='rule')
    message = fields.Text(string="Explanation", required=True, readonly=True)
    evidence = fields.Json(readonly=True)
    signature = fields.Char(readonly=True)
    state = fields.Selection(
        selection=[('open', "Open"), ('corrected', "Corrected"), ('overridden', "Accepted by an approver")],
        required=True,
        readonly=True,
        default='open',
    )
    reason = fields.Text(readonly=True)
    resolved_by_id = fields.Many2one('res.users', readonly=True)
    resolved_on = fields.Datetime(readonly=True)

    @api.depends('severity')
    def _compute_severity_order(self):
        for anomaly in self:
            anomaly.severity_order = SEVERITY_ORDER.get(anomaly.severity, 0)

    @api.model
    def _get_signature(self, finding):
        """Identify a finding, so that an accepted anomaly stays accepted only while its facts are the same."""
        content = json.dumps([finding['code'], finding['key']], sort_keys=True, default=str)
        return hashlib.sha256(content.encode()).hexdigest()

    @api.model
    def _synchronize(self, run, findings):
        """Bring the anomalies found by checks in line with the present state of the bill.

        :param findings: list of dicts with ``code``, ``severity``, ``key``, ``message`` and ``evidence``
        :return: anomalies that the approver has not seen before
        """
        existing = {anomaly.signature: anomaly for anomaly in run.anomaly_ids if anomaly.source == 'rule'}
        current = {self._get_signature(finding): finding for finding in findings}
        for signature, anomaly in existing.items():
            if anomaly.state == 'open' and signature not in current:
                anomaly.write({'state': 'corrected', 'resolved_on': fields.Datetime.now()})
        new = self.browse()
        for signature, finding in current.items():
            anomaly = existing.get(signature)
            if not anomaly:
                new |= self._create_finding(run, finding, signature=signature)
            elif anomaly.state == 'corrected':
                anomaly.write({'state': 'open', 'resolved_on': False})
                new |= anomaly
        return new

    @api.model
    def _create_finding(self, run, finding, **values):
        return self.create({
            'run_id': run.id,
            'code': finding['code'],
            'severity': finding['severity'],
            'message': finding['message'],
            'evidence': finding.get('evidence') or [],
            **values,
        })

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
