from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.krafikov_account_bill_agent_nowpayments.lib.nowpayments import (
    PayoutError,
)
from odoo.addons.krafikov_account_bill_agent_nowpayments.models.res_company import (
    CREDENTIALS,
)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    krafikov_nowpayments_mode = fields.Selection(related='company_id.krafikov_nowpayments_mode', readonly=False, required=True)
    krafikov_nowpayments_journal_id = fields.Many2one(
        related='company_id.krafikov_nowpayments_journal_id', readonly=False,
    )
    krafikov_payout_limit = fields.Monetary(
        related='company_id.krafikov_payout_limit', readonly=False, currency_field='krafikov_company_currency_id',
    )
    krafikov_payout_day_limit = fields.Monetary(
        related='company_id.krafikov_payout_day_limit', readonly=False, currency_field='krafikov_company_currency_id',
    )
    krafikov_payout_max_deviation = fields.Float(related='company_id.krafikov_payout_max_deviation', readonly=False)
    krafikov_payout_quote_minutes = fields.Integer(related='company_id.krafikov_payout_quote_minutes', readonly=False)
    krafikov_payout_separate_approver = fields.Boolean(
        related='company_id.krafikov_payout_separate_approver', readonly=False,
    )
    krafikov_nowpayments_api_key = fields.Char(
        string="NOWPayments API Key", compute='_compute_krafikov_nowpayments_credentials',
        inverse='_inverse_krafikov_nowpayments_credentials', groups='base.group_system',
    )
    krafikov_nowpayments_email = fields.Char(
        string="NOWPayments Email", compute='_compute_krafikov_nowpayments_credentials',
        inverse='_inverse_krafikov_nowpayments_credentials', groups='base.group_system',
    )
    krafikov_nowpayments_password = fields.Char(
        string="NOWPayments Password", compute='_compute_krafikov_nowpayments_credentials',
        inverse='_inverse_krafikov_nowpayments_credentials', groups='base.group_system',
    )

    @api.depends('company_id')
    def _compute_krafikov_nowpayments_credentials(self):
        parameters = self.env['ir.config_parameter']
        for settings in self:
            for name in CREDENTIALS:
                settings[f'krafikov_nowpayments_{name}'] = parameters.get_str(
                    settings.company_id._krafikov_nowpayments_key(name),
                )

    def _inverse_krafikov_nowpayments_credentials(self):
        parameters = self.env['ir.config_parameter']
        for settings in self:
            for name in CREDENTIALS:
                parameters.set_str(
                    settings.company_id._krafikov_nowpayments_key(name),
                    (settings[f'krafikov_nowpayments_{name}'] or '').strip(),
                )

    def action_krafikov_test_nowpayments(self):
        """Log in and read the balance with the saved credentials. Sends no money."""
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(self.env._("Only an administrator can test the connection."))
        try:
            balances = self.env.company._krafikov_get_nowpayments_client(simulated=False).test_connection()
        except PayoutError as error:
            raise UserError(str(error)) from error
        codes = self.env['krafikov.stablecoin'].search([]).mapped('code')
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': self.env._("NOWPayments answered"),
                'message': self.env._("Balance: %s", ', '.join(
                    f'{balances[code]} {code.upper()}' for code in codes if balances.get(code)
                ) or self.env._("no stablecoins")),
            },
        }
