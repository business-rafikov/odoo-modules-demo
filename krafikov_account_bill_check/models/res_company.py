from odoo import api, fields, models
from odoo.exceptions import ValidationError

FLAGS = [('yellow', "Yellow"), ('red', "Red")]
FLAG_LEVELS = [False, 'yellow', 'red']


class ResCompany(models.Model):
    _inherit = 'res.company'

    krafikov_bill_check_scope = fields.Selection(
        selection=[
            ('manual', "Only bills for which somebody asks"),
            ('imported', "Imported electronic invoices too"),
            ('all', "All new vendor bills"),
        ],
        string="Bills to Check", required=True, default='manual',
        help="Checked bills need the approval of a person. Bills read by the AI agent are always checked.",
    )
    krafikov_bill_approver_id = fields.Many2one(
        comodel_name='res.users',
        string="Default Bill Approver",
        help="Receives the task to approve bills. If empty, the first user with the right to approve is chosen.",
    )
    krafikov_bill_separate_approver = fields.Boolean(
        string="Separate Bill Approver",
        help="The person who uploaded a bill cannot approve it.",
    )

    krafikov_flag_info = fields.Selection(FLAGS, string="Flag for Information")
    krafikov_flag_warning = fields.Selection(FLAGS, string="Flag for Warnings", default='yellow')
    krafikov_flag_blocking = fields.Selection(FLAGS, string="Flag for Blocking Anomalies", default='red')
    krafikov_flag_count = fields.Integer(
        string="Many Anomalies", default=3,
        help="From this number of open warnings and blocking anomalies, the flag is one level higher. 0 switches this off.",
    )
    krafikov_flag_amount = fields.Monetary(
        string="Large Bill with Anomalies", currency_field='currency_id', default=5000,
        help="From this total, the flag of a bill with open anomalies is one level higher. 0 switches this off.",
    )
    krafikov_flag_amount_always = fields.Monetary(
        string="Large Bill without Anomalies", currency_field='currency_id',
        help="From this total, a bill gets at least a yellow flag, even without anomalies. 0 switches this off.",
    )

    @api.constrains('krafikov_flag_count', 'krafikov_flag_amount', 'krafikov_flag_amount_always')
    def _krafikov_check_flag_limits(self):
        for company in self:
            if min(company.krafikov_flag_count, company.krafikov_flag_amount, company.krafikov_flag_amount_always) < 0:
                raise ValidationError(self.env._("The limits for flags must not be negative."))

    def write(self, vals):
        result = super().write(vals)
        if any(name.startswith('krafikov_flag_') for name in vals):
            # Bills that are already decided keep the flag they had.
            self.env['account.move'].sudo().search([
                ('company_id', 'in', self.ids), ('state', '=', 'draft'), ('krafikov_approval_state', '!=', False),
            ])._krafikov_update_severity()
        return result

    def _krafikov_get_flag(self, severities, amount):
        """Return the flag of a bill.

        :param list severities: severities of the open anomalies
        :param float amount: total of the bill in the currency of the company
        """
        self.ensure_one()
        level = max((
            FLAG_LEVELS.index(self[f'krafikov_flag_{severity}'] or False) for severity in severities
        ), default=0)
        if severities:
            serious = [severity for severity in severities if severity != 'info']
            level += bool(self.krafikov_flag_count and len(serious) >= self.krafikov_flag_count)
            level += bool(self.krafikov_flag_amount and amount >= self.krafikov_flag_amount)
        if self.krafikov_flag_amount_always and amount >= self.krafikov_flag_amount_always:
            level = max(level, 1)
        return FLAG_LEVELS[min(level, len(FLAG_LEVELS) - 1)]

    def _krafikov_get_bill_approver(self, excluded=None):
        """Return the user who should approve bills of this company, or an empty recordset."""
        self.ensure_one()
        group = self.env.ref('krafikov_account_bill_check.group_bill_approver')
        approvers = group.sudo().all_user_ids.filtered(
            lambda user: user.active and not user.share and not user._is_superuser() and self in user.company_ids,
        ).sorted('id')
        if excluded:
            approvers -= excluded
        default = self.sudo().krafikov_bill_approver_id
        return default if default in approvers else approvers[:1]
