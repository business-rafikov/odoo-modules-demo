from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    krafikov_ai_connection_id = fields.Many2one(related='company_id.krafikov_ai_connection_id', readonly=False)
    krafikov_ai_max_turns = fields.Integer(related='company_id.krafikov_ai_max_turns', readonly=False)
    krafikov_ai_max_tokens = fields.Integer(related='company_id.krafikov_ai_max_tokens', readonly=False)
    krafikov_ai_time_limit = fields.Integer(related='company_id.krafikov_ai_time_limit', readonly=False)
    krafikov_ai_max_attempts = fields.Integer(related='company_id.krafikov_ai_max_attempts', readonly=False)
    krafikov_ai_retry_delay = fields.Integer(related='company_id.krafikov_ai_retry_delay', readonly=False)
    krafikov_ai_max_file_size = fields.Integer(related='company_id.krafikov_ai_max_file_size', readonly=False)
    krafikov_ai_max_pages = fields.Integer(related='company_id.krafikov_ai_max_pages', readonly=False)
    krafikov_ai_hour_budget = fields.Integer(related='company_id.krafikov_ai_hour_budget', readonly=False)
    krafikov_ai_day_budget = fields.Integer(related='company_id.krafikov_ai_day_budget', readonly=False)
    krafikov_ai_month_budget = fields.Integer(related='company_id.krafikov_ai_month_budget', readonly=False)
    krafikov_ai_hour_used = fields.Integer(compute='_compute_krafikov_ai_used')
    krafikov_ai_day_used = fields.Integer(compute='_compute_krafikov_ai_used')
    krafikov_ai_month_used = fields.Integer(compute='_compute_krafikov_ai_used')
    krafikov_ai_timeout = fields.Integer(related='krafikov_ai_connection_id.timeout', readonly=False)
    krafikov_ai_max_output_tokens = fields.Integer(
        related='krafikov_ai_connection_id.max_output_tokens', readonly=False,
    )

    @api.depends('company_id')
    def _compute_krafikov_ai_used(self):
        for settings in self:
            for period, tokens in settings.company_id._krafikov_get_ai_usage().items():
                settings[f'krafikov_ai_{period}_used'] = tokens
