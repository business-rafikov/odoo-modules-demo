from odoo import fields, models
from odoo.exceptions import UserError

from odoo.addons.krafikov_account_bill_agent_nowpayments.models.krafikov_stablecoin_payout import (
    FINAL_STATES,
)

INTERNAL_GROUPS = 'account.group_account_readonly,account.group_account_invoice'


class AccountMove(models.Model):
    _inherit = 'account.move'

    krafikov_payout_ids = fields.One2many(
        'krafikov.stablecoin.payout', 'move_id', string="Stablecoin Payouts", readonly=True, groups=INTERNAL_GROUPS,
    )
    krafikov_payout_count = fields.Integer(compute='_compute_krafikov_payout', groups=INTERNAL_GROUPS)
    krafikov_can_prepare_payout = fields.Boolean(compute='_compute_krafikov_payout', groups=INTERNAL_GROUPS)

    def _compute_krafikov_payout(self):
        for move in self:
            payouts = move.sudo().krafikov_payout_ids
            move.krafikov_payout_count = len(payouts)
            move.krafikov_can_prepare_payout = (
                move.move_type == 'in_invoice'
                and move.state == 'posted'
                and move.payment_state in ('not_paid', 'partial')
                and move.company_id.sudo().krafikov_nowpayments_mode != 'off'
                and not payouts.filtered(lambda payout: payout.state not in FINAL_STATES)
            )

    def _krafikov_check_no_open_payout(self):
        """While money may be on its way, the bill must neither be paid in another way nor be reopened."""
        payouts = self.sudo().krafikov_payout_ids.filtered(
            lambda payout: payout.state not in ('to_approve', *FINAL_STATES) and not payout.simulated,
        )
        if payouts:
            raise UserError(self.env._(
                "A stablecoin payout for %(bill)s is under way (%(payout)s). Wait until it is finished.",
                bill=payouts[0].move_id.display_name, payout=payouts[0].name,
            ))

    def button_draft(self):
        self._krafikov_check_no_open_payout()
        return super().button_draft()

    def action_krafikov_prepare_payout(self):
        self.ensure_one()
        self.env['krafikov.stablecoin.payout']._check_bill(self.sudo())
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Pay in Stablecoin"),
            'res_model': 'krafikov.stablecoin.payout.prepare',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_move_id': self.id},
        }

    def action_krafikov_open_payouts(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'krafikov_account_bill_agent_nowpayments.krafikov_stablecoin_payout_action',
        )
        payouts = self.sudo().krafikov_payout_ids
        if len(payouts) == 1:
            return {**action, 'views': [(False, 'form')], 'res_id': payouts.id}
        return {**action, 'domain': [('move_id', '=', self.id)]}
