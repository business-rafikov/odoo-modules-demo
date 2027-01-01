from odoo import api, models


class KrafikovFindingRules(models.AbstractModel):
    """What all checks that find anomalies have in common."""
    _name = 'krafikov.finding.rules'
    _description = "Basis of Checks"

    @api.model
    def _finding(self, code, severity, key, message, *evidence):
        """
        :param key: the facts behind the finding, independent of the language
        :param evidence: tuples (label, expected value, found value)
        """
        return {
            'code': code,
            'severity': severity,
            'key': key,
            'message': message,
            'evidence': [
                {'label': label, 'expected': str(expected or ''), 'found': str(found or '')}
                for label, expected, found in evidence
            ],
        }
