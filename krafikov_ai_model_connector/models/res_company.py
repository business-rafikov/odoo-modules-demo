from dataclasses import fields as dataclass_fields

from odoo import fields, models

from odoo.addons.krafikov_ai_model_connector.providers import Limits


class ResCompany(models.Model):
    _inherit = 'res.company'

    krafikov_ai_connection_id = fields.Many2one(
        comodel_name='krafikov.ai.connection',
        string="AI Connection",
        ondelete='restrict',
        default=lambda self: self.env.ref(
            'krafikov_ai_model_connector.connection_claude_haiku', raise_if_not_found=False,
        ),
        groups='base.group_system',
    )
    krafikov_ai_max_turns = fields.Integer(
        string="AI Answers per Task", required=True, default=Limits.max_turns, groups='base.group_system',
        help="How many times the AI model may be asked within one task.",
    )
    krafikov_ai_max_tokens = fields.Integer(
        string="AI Tokens per Task", required=True, default=Limits.max_tokens, groups='base.group_system',
        help="Input and output tokens together. No further question is asked once the limit is reached.",
    )
    krafikov_ai_time_limit = fields.Integer(
        string="AI Time per Task (seconds)", required=True, default=Limits.time_limit, groups='base.group_system',
        help="Must stay below the time limit that the Odoo server sets for scheduled actions, 120 seconds by default.",
    )
    krafikov_ai_max_attempts = fields.Integer(
        string="AI Attempts", required=True, default=Limits.max_attempts, groups='base.group_system',
        help="How many times a task is tried when the AI service is temporarily unavailable.",
    )
    krafikov_ai_retry_delay = fields.Integer(
        string="AI Retry Delay (minutes)", required=True, default=Limits.retry_delay, groups='base.group_system',
        help="Waiting time before the second attempt. It doubles with every further attempt.",
    )
    krafikov_ai_max_file_size = fields.Integer(
        string="AI File Size (MB)", required=True, default=Limits.max_file_size, groups='base.group_system',
        help="Larger files are not sent to the AI model.",
    )
    krafikov_ai_max_pages = fields.Integer(
        string="AI PDF Pages", required=True, default=Limits.max_pages, groups='base.group_system',
        help="PDF files with more pages are not sent to the AI model.",
    )

    _krafikov_ai_limits_positive = models.Constraint(
        """CHECK (krafikov_ai_max_turns > 0 AND krafikov_ai_max_tokens > 0 AND krafikov_ai_time_limit > 0
            AND krafikov_ai_max_attempts > 0 AND krafikov_ai_retry_delay > 0
            AND krafikov_ai_max_file_size > 0 AND krafikov_ai_max_pages > 0)""",
        "All AI limits must be greater than zero.",
    )

    def _krafikov_get_ai_limits(self):
        """Return the limits of AI usage that an administrator set for this company."""
        self.ensure_one()
        company = self.sudo()
        return Limits(**{field.name: company[f'krafikov_ai_{field.name}'] for field in dataclass_fields(Limits)})
