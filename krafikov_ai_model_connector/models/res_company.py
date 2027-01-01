from dataclasses import fields as dataclass_fields
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import fields, models
from odoo.tools import format_datetime

from odoo.addons.krafikov_ai_model_connector.providers import AIBudgetError, Limits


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

    krafikov_ai_hour_budget = fields.Integer(
        string="AI Tokens per Hour", required=True, default=1_000_000, groups='base.group_system',
        help="No new task begins after this number of tokens, until the next hour. 0 means no limit.",
    )
    krafikov_ai_day_budget = fields.Integer(
        string="AI Tokens per Day", required=True, default=5_000_000, groups='base.group_system',
        help="No new task begins after this number of tokens, until the next day. 0 means no limit.",
    )
    krafikov_ai_month_budget = fields.Integer(
        string="AI Tokens per Month", required=True, default=50_000_000, groups='base.group_system',
        help="No new task begins after this number of tokens, until the next month. 0 means no limit.",
    )

    _krafikov_ai_budgets_not_negative = models.Constraint(
        'CHECK (krafikov_ai_hour_budget >= 0 AND krafikov_ai_day_budget >= 0 AND krafikov_ai_month_budget >= 0)',
        "AI budgets must not be negative.",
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

    # -------------------------------------------------------------------------
    # Budgets
    # -------------------------------------------------------------------------

    def _krafikov_get_ai_periods(self):
        """Return begin and end of the present hour, day and month, in UTC without time zone.

        Days and months are those of the time zone in the address of the company.
        """
        self.ensure_one()
        zone = ZoneInfo(self.sudo().partner_id.tz or 'UTC')
        now = fields.Datetime.now().replace(tzinfo=UTC).astimezone(zone)
        today = now.date()
        month = today.replace(day=1)

        def midnight(day):
            return datetime.combine(day, time(), zone).astimezone(UTC).replace(tzinfo=None)

        hour = now.replace(minute=0, second=0, microsecond=0).astimezone(UTC).replace(tzinfo=None)
        return {
            'hour': (hour, hour + timedelta(hours=1)),
            'day': (midnight(today), midnight(today + timedelta(days=1))),
            'month': (midnight(month), midnight((month + timedelta(days=32)).replace(day=1))),
        }

    def _krafikov_get_ai_usage(self):
        """Return the tokens used in the present hour, day and month."""
        self.ensure_one()
        Usage = self.env['krafikov.ai.usage'].sudo()
        return {
            period: Usage._read_group(
                [('company_id', '=', self.id), ('date', '>=', begin)], aggregates=['tokens:sum'],
            )[0][0] or 0
            for period, (begin, _end) in self._krafikov_get_ai_periods().items()
        }

    def _krafikov_check_ai_budget(self):
        """Make sure that a new task may begin.

        :raise AIBudgetError: if a budget is used up. If there are several, the one that lasts longest counts.
        """
        self.ensure_one()
        company = self.sudo()
        used = company._krafikov_get_ai_usage()
        ends = {period: end for period, (_begin, end) in company._krafikov_get_ai_periods().items()}
        exhausted = [
            period for period in used
            if 0 < company[f'krafikov_ai_{period}_budget'] <= used[period]
        ]
        if not exhausted:
            return
        period = max(exhausted, key=ends.get)
        zone = company.partner_id.tz or 'UTC'
        end = f"{format_datetime(self.env, ends[period], tz=zone, dt_format='short')} ({zone})"
        raise AIBudgetError({
            'hour': self.env._("The AI budget of this hour is used up. The AI continues on %s.", end),
            'day': self.env._("The AI budget of this day is used up. The AI continues on %s.", end),
            'month': self.env._("The AI budget of this month is used up. The AI continues on %s.", end),
        }[period], period, ends[period])
