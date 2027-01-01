import os

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.krafikov_account_bill_agent_nowpayments.lib.nowpayments import (
    NowPaymentsClient,
    SimulatedClient,
)

CREDENTIALS = ('api_key', 'email', 'password')


class ResCompany(models.Model):
    _inherit = 'res.company'

    krafikov_nowpayments_mode = fields.Selection(
        selection=[
            ('off', "Off"),
            ('simulation', "Simulation, no money is sent"),
            ('live', "Live, real money is sent"),
        ],
        string="Stablecoin Payouts",
        required=True,
        default='simulation',
    )
    krafikov_nowpayments_journal_id = fields.Many2one(
        'account.journal', string="Journal of the NOWPayments Balance", check_company=True,
        domain="[('type', 'in', ('bank', 'cash'))]",
        help="Payments of bills are entered here when NOWPayments has sent the money.",
    )
    krafikov_payout_limit = fields.Monetary(
        string="Limit per Payout", currency_field='currency_id', default=1000, help="0 means no limit.",
    )
    krafikov_payout_day_limit = fields.Monetary(
        string="Limit per Day", currency_field='currency_id', default=5000, help="0 means no limit.",
    )
    krafikov_payout_max_deviation = fields.Float(
        string="Allowed Deviation of the Rate (%)", default=2,
        help="Largest difference between the amount quoted by NOWPayments and the value of the bill in US dollars.",
    )
    krafikov_payout_quote_minutes = fields.Integer(
        string="Validity of a Quote (minutes)", default=30, help="Afterwards, the quote must be updated before the approval.",
    )
    krafikov_payout_separate_approver = fields.Boolean(
        string="Separate Payout Approver", default=True, help="The person who prepared a payout cannot approve it.",
    )

    @api.constrains(
        'krafikov_payout_limit', 'krafikov_payout_day_limit', 'krafikov_payout_max_deviation',
        'krafikov_payout_quote_minutes',
    )
    def _krafikov_check_payout_limits(self):
        for company in self:
            if min(company.krafikov_payout_limit, company.krafikov_payout_day_limit,
                   company.krafikov_payout_max_deviation) < 0 or company.krafikov_payout_quote_minutes < 1:
                raise ValidationError(self.env._("The limits of stablecoin payouts must not be negative."))

    def _krafikov_nowpayments_key(self, name):
        self.ensure_one()
        return f'krafikov_nowpayments.{name}.{self.id}'

    def _krafikov_get_nowpayments_client(self, simulated, payout=None):
        """
        :param bool simulated: whether the payout was prepared as a simulation
        """
        self.ensure_one()
        if simulated:
            return SimulatedClient(payout)
        parameters = self.env['ir.config_parameter'].sudo()
        return NowPaymentsClient(*(
            parameters.get_str(self._krafikov_nowpayments_key(name))
            or os.environ.get(f'KRAFIKOV_NOWPAYMENTS_{name.upper()}')
            for name in CREDENTIALS
        ))
