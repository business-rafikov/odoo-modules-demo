import hashlib
import json

from odoo import api, fields, models

SEVERITIES = [('info', "Information"), ('warning', "Warning"), ('blocking', "Blocking")]
SEVERITY_ORDER = {severity: index for index, (severity, _label) in enumerate(SEVERITIES)}


class KrafikovFinding(models.AbstractModel):
    """What all anomalies have in common. A model that inherits it adds ``code`` and the field of its parent."""
    _name = 'krafikov.finding'
    _description = "Anomaly"
    # Name of the many2one field to the record that was checked. That record has a field ``anomaly_ids``.
    _parent_field = None

    severity = fields.Selection(SEVERITIES, required=True, readonly=True)
    severity_order = fields.Integer(compute='_compute_severity_order', store=True)
    source = fields.Selection([('rule', "Check")], required=True, readonly=True, default='rule')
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
        """Identify a finding, so that an accepted anomaly stays accepted only while its facts are the same.

        The severity belongs to it: the same facts can become more serious when Odoo learns more about the vendor.
        """
        content = json.dumps([finding['code'], finding['severity'], finding['key']], sort_keys=True, default=str)
        return hashlib.sha256(content.encode()).hexdigest()

    @api.model
    def _synchronize(self, parent, findings):
        """Bring the anomalies found by checks in line with the present state of the checked record.

        :param findings: list of dicts with ``code``, ``severity``, ``key``, ``message`` and ``evidence``
        :return: anomalies that the approver has not seen before
        """
        existing = {anomaly.signature: anomaly for anomaly in parent.anomaly_ids if anomaly.source == 'rule'}
        current = {self._get_signature(finding): finding for finding in findings}
        for signature, anomaly in existing.items():
            if anomaly.state == 'open' and signature not in current:
                anomaly.write({'state': 'corrected', 'resolved_on': fields.Datetime.now()})
        new = self.browse()
        for signature, finding in current.items():
            anomaly = existing.get(signature)
            if not anomaly:
                new |= self._create_finding(parent, finding, signature=signature)
            elif anomaly.state == 'corrected':
                anomaly.write({'state': 'open', 'resolved_on': False})
                new |= anomaly
        return new

    @api.model
    def _create_finding(self, parent, finding, **values):
        return self.create({
            self._parent_field: parent.id,
            'code': finding['code'],
            'severity': finding['severity'],
            'message': finding['message'],
            'evidence': finding.get('evidence') or [],
            **values,
        })
