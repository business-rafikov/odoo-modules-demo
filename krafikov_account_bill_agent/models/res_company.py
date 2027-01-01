from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    krafikov_bill_agent_enabled = fields.Boolean(string="Bill Agent", default=True)
    krafikov_bill_approver_id = fields.Many2one(
        comodel_name='res.users',
        string="Default Bill Approver",
        help="Receives the task to approve bills. If empty, the first user with the right to approve is chosen.",
    )
    krafikov_bill_separate_approver = fields.Boolean(
        string="Separate Bill Approver",
        help="The person who uploaded a bill cannot approve it.",
    )
    krafikov_bill_cover_einvoices = fields.Boolean(
        string="Check Electronic Invoices",
        help="Imported electronic invoices are checked and need an approval too. They are not sent to the AI.",
    )

    def _krafikov_get_bill_approver(self, excluded=None):
        """Return the user who should approve bills of this company, or an empty recordset."""
        self.ensure_one()
        group = self.env.ref('krafikov_account_bill_agent.group_bill_approver')
        approvers = group.sudo().all_user_ids.filtered(
            lambda user: user.active and not user.share and not user._is_superuser() and self in user.company_ids,
        ).sorted('id')
        if excluded:
            approvers -= excluded
        default = self.sudo().krafikov_bill_approver_id
        return default if default in approvers else approvers[:1]
