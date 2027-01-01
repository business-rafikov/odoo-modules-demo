from datetime import timedelta

from odoo import api, fields, models

# The longest budget is a month. Older records only serve as statistics.
KEEP_DAYS = 400


class KrafikovAiUsage(models.Model):
    """The tokens of one task or question. The budgets of a company are compared with the sum of these records."""
    _name = 'krafikov.ai.usage'
    _description = "AI Usage"
    _order = 'date desc, id desc'
    _rec_name = 'model'

    date = fields.Datetime(required=True, readonly=True, default=fields.Datetime.now)
    company_id = fields.Many2one('res.company', required=True, readonly=True, ondelete='cascade')
    connection_id = fields.Many2one('krafikov.ai.connection', readonly=True, ondelete='set null')
    model = fields.Char(readonly=True)
    input_tokens = fields.Integer(readonly=True)
    output_tokens = fields.Integer(readonly=True)
    tokens = fields.Integer(compute='_compute_tokens', store=True)

    _company_date_idx = models.Index('(company_id, date)')

    @api.depends('input_tokens', 'output_tokens')
    def _compute_tokens(self):
        for usage in self:
            usage.tokens = usage.input_tokens + usage.output_tokens

    @api.autovacuum
    def _gc_old_usage(self):
        self.search([('date', '<', fields.Datetime.now() - timedelta(days=KEEP_DAYS))]).unlink()
