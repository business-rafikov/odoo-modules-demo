from odoo import fields, models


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
    krafikov_ai_timeout = fields.Integer(related='krafikov_ai_connection_id.timeout', readonly=False)
    krafikov_ai_max_output_tokens = fields.Integer(
        related='krafikov_ai_connection_id.max_output_tokens', readonly=False,
    )
