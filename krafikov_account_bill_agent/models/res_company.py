from datetime import timedelta

from odoo import fields, models

BUDGET_FIELDS = {'krafikov_ai_hour_budget', 'krafikov_ai_day_budget', 'krafikov_ai_month_budget'}


class ResCompany(models.Model):
    _inherit = 'res.company'

    krafikov_bill_agent_enabled = fields.Boolean(string="Bill Agent", default=True)
    krafikov_read_twice = fields.Boolean(string="Read Important Values Twice", default=True)
    # The last notice to the administrators about a budget that is used up.
    krafikov_ai_notice_period = fields.Char(groups='base.group_system')
    krafikov_ai_notice_date = fields.Datetime(groups='base.group_system')

    def write(self, vals):
        result = super().write(vals)
        if BUDGET_FIELDS & vals.keys():
            # A higher budget takes effect at once. If it is still too low, the documents go on waiting.
            self.env['krafikov.bill.check'].sudo()._wake_up_waiting_for_budget(self)
        return result

    def _krafikov_notify_ai_budget(self, error):
        """Tell the administrators that documents are waiting, at most once a day for each kind of budget."""
        self.ensure_one()
        company = self.sudo()
        now = fields.Datetime.now()
        if (
            company.krafikov_ai_notice_period == error.period
            and company.krafikov_ai_notice_date > now - timedelta(days=1)
        ):
            return
        company.write({'krafikov_ai_notice_period': error.period, 'krafikov_ai_notice_date': now})
        administrators = self.env.ref('base.group_system').sudo().all_user_ids.filtered(
            lambda user: user.active and not user._is_superuser() and company in user.company_ids,
        )
        if administrators:
            self.env['mail.thread'].sudo().message_notify(
                partner_ids=administrators.partner_id.ids,
                subject=self.env._("AI budget used up: %s", company.name),
                body=self.env._(
                    "%s Until then, new supplier invoices wait. The budget can be changed in Settings > AI Connector.",
                    error,
                ),
            )
