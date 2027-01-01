import json

from odoo import api, fields, models


class KrafikovBillCheck(models.Model):
    """One check of one bill, with its anomalies.

    Another module, such as an AI agent, can read the document first. Until it has finished, the state is
    ``queued`` or ``running``. What it read is the ``proposal``, which the rules compare with the bill.
    """
    _name = 'krafikov.bill.check'
    _description = "Vendor Bill Check"
    _order = 'id desc'

    move_id = fields.Many2one('account.move', string="Bill", required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='move_id.company_id', store=True, index=True)
    attachment_id = fields.Many2one('ir.attachment', string="Document", ondelete='set null', index='btree_not_null')
    kind = fields.Selection(selection=[('checks', "Checks only")], required=True, default='checks')
    state = fields.Selection(
        selection=[
            ('queued', "Waiting"),
            ('running', "Reading"),
            ('done', "Done"),
            ('failed', "Failed"),
            ('cancelled', "Replaced"),
        ],
        required=True,
        default='done',
        index=True,
    )
    requested_by_id = fields.Many2one('res.users', help="The person who uploaded the document or asked for the check.")
    proposal = fields.Json()
    proposal_text = fields.Text(string="Read from the Document", compute='_compute_proposal_text')
    finished_on = fields.Datetime()
    note = fields.Text(string="Message", help="Why the document could not be read, or what the user should know.")
    anomaly_ids = fields.One2many('krafikov.bill.anomaly', 'check_id')

    @api.depends('move_id')
    def _compute_display_name(self):
        for check in self:
            check.display_name = self.env._("Check %(check)s of %(bill)s", check=check.id, bill=check.move_id.display_name)

    @api.depends('proposal')
    def _compute_proposal_text(self):
        for check in self:
            check.proposal_text = json.dumps(check.proposal, indent=2, ensure_ascii=False) if check.proposal else False
