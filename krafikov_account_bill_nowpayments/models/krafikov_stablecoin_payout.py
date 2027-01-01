import hashlib
import json
import logging
import re
import uuid
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields, models, modules
from odoo.exceptions import AccessError, LockError, UserError
from odoo.tools import SQL

from odoo.addons.krafikov_account_bill_nowpayments.lib.nowpayments import (
    PayoutError,
    PayoutRefusedError,
    PayoutUncertainError,
    to_amount,
)
from odoo.addons.krafikov_account_bill_nowpayments.models.krafikov_stablecoin_payout_rules import (
    SPENDING_STATES,
)
from odoo.addons.krafikov_account_vendor_wallet.lib.wallets import (
    NETWORKS,
    address_key,
    clean_address,
)

_logger = logging.getLogger(__name__)

FINAL_STATES = ('finished', 'rejected', 'cancelled')
# States in which NOWPayments knows the payout, and its status can change.
POLLED_STATES = ('code', 'processing', 'failed')
# NOWPayments rejects unconfirmed payouts after one hour. Later, an unknown one cannot be sent any more.
UNKNOWN_HOURS = 2
# NOWPayments accepts 10 attempts.
MAX_CODE_ATTEMPTS = 5
SENDING_MINUTES = 10


class KrafikovStablecoinPayout(models.Model):
    """One payment of one bill in a stablecoin.

    Users never write to a payout directly, only through its methods. They follow one rule: a payout is never
    requested twice. Before a request leaves, its state is stored for good. When the answer is unclear, a person
    decides after NOWPayments has been asked.
    """
    _name = 'krafikov.stablecoin.payout'
    _description = "Stablecoin Payout"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    # Everybody who can read a payout can write a comment.
    _mail_post_access = 'read'

    name = fields.Char(required=True, readonly=True, copy=False)
    state = fields.Selection(
        selection=[
            ('to_approve', "Waiting for approval"),
            ('sending', "Being requested"),
            ('unknown', "Unclear"),
            ('code', "Waiting for the code"),
            ('processing', "Being sent"),
            ('failed', "Failed, may still be sent"),
            ('finished', "Sent"),
            ('rejected', "Rejected by NOWPayments"),
            ('cancelled', "Cancelled"),
        ],
        string="Status", required=True, readonly=True, default='to_approve', index=True, tracking=True,
    )
    simulated = fields.Boolean(string="Simulation", readonly=True)
    move_id = fields.Many2one('account.move', string="Bill", required=True, readonly=True, index=True, ondelete='restrict')
    company_id = fields.Many2one(related='move_id.company_id', store=True, index=True)
    partner_id = fields.Many2one('res.partner', string="Vendor", required=True, readonly=True, index=True, ondelete='restrict')
    currency_id = fields.Many2one(related='move_id.currency_id', store=True)
    bill_amount = fields.Monetary(string="Amount of the Bill", readonly=True)
    bill_invoice_date = fields.Date(related='move_id.invoice_date', store=True, string="Bill Date")

    wallet_id = fields.Many2one('krafikov.partner.wallet', required=True, readonly=True, ondelete='restrict')
    # The address is stored again, so that a payout always shows what was really approved and paid.
    address = fields.Char(required=True, readonly=True)
    network = fields.Selection(related='coin_id.network')
    memo = fields.Char(readonly=True)
    printed_address = fields.Char(
        string="Wallet on the Invoice", readonly=True, help="As the person who prepared the payout entered it.",
    )
    printed_network = fields.Selection(
        selection=[(code, label) for code, (label, _format) in NETWORKS.items()], string="Network on the Invoice", readonly=True,
    )
    printed_memo = fields.Char(string="Memo on the Invoice", readonly=True)
    coin_id = fields.Many2one('krafikov.stablecoin', string="Coin", required=True, readonly=True, ondelete='restrict')
    coin_code = fields.Char(required=True, readonly=True)
    coin_amount = fields.Float(string="Amount in Coins", digits=(20, 6), readonly=True)
    fee_estimate = fields.Float(
        string="Expected Network Fee", digits=(20, 6), readonly=True,
        help="Taken from the balance at NOWPayments, in the same coin.",
    )
    fee = fields.Char(string="Network Fee", readonly=True)
    quoted_on = fields.Datetime(readonly=True)

    anomaly_ids = fields.One2many('krafikov.stablecoin.payout.anomaly', 'payout_id', string="Anomalies", readonly=True)
    blocking_count = fields.Integer(compute='_compute_blocking_count')
    bill_open_count = fields.Integer(compute='_compute_bill_anomalies')
    bill_accepted_count = fields.Integer(compute='_compute_bill_anomalies')
    fingerprint = fields.Char(compute='_compute_fingerprint')

    prepared_by_id = fields.Many2one('res.users', readonly=True)
    approved_by_id = fields.Many2one('res.users', readonly=True)
    approved_on = fields.Datetime(readonly=True)
    confirmed_by_id = fields.Many2one('res.users', readonly=True)
    requested_on = fields.Datetime(readonly=True)
    finished_on = fields.Datetime(readonly=True)
    code_attempts = fields.Integer(readonly=True)

    external_id = fields.Char(string="Our Identifier", required=True, readonly=True, copy=False)
    batch_reference = fields.Char(string="NOWPayments Batch", readonly=True, copy=False)
    withdrawal_reference = fields.Char(string="NOWPayments Payout", readonly=True, copy=False)
    transaction_hash = fields.Char(string="Transaction Hash", readonly=True, copy=False)
    note = fields.Text(readonly=True)
    payment_id = fields.Many2one('account.payment', readonly=True, copy=False, ondelete='set null')

    _one_open_payout = models.UniqueIndex(
        "(move_id) WHERE state NOT IN ('finished', 'rejected', 'cancelled')",
        "Another payout of this bill is not finished yet.",
    )
    _unique_external_id = models.Constraint('UNIQUE (external_id)', "The identifier of a payout must be unique.")

    # -------------------------------------------------------------------------
    # Protection
    # -------------------------------------------------------------------------

    def _check_superuser(self):
        # The access rights say the same. This also covers rights that another module might add.
        if not self.env.su:
            raise AccessError(self.env._("A payout can only be changed with its buttons."))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_superuser()
        return super().create(vals_list)

    def write(self, vals):
        if vals.keys() & self._get_protected_fields():
            self._check_superuser()
        return super().write(vals)

    @api.model
    def _get_protected_fields(self):
        return {name for name, field in self._fields.items() if field._module == 'krafikov_account_bill_nowpayments'}

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(self.env._("Payouts cannot be deleted."))

    def copy(self, default=None):
        raise UserError(self.env._("Payouts cannot be duplicated."))

    # -------------------------------------------------------------------------
    # Computed fields
    # -------------------------------------------------------------------------

    @api.depends('anomaly_ids.state', 'anomaly_ids.severity')
    def _compute_blocking_count(self):
        for payout in self:
            payout.blocking_count = len(payout._get_blocking_anomalies())

    @api.depends('move_id')
    def _compute_bill_anomalies(self):
        """Only inform the approver. What the anomalies are is the business of the bill."""
        for payout in self:
            counts = payout.sudo().move_id._krafikov_count_anomalies()
            payout.bill_open_count = counts['open']
            payout.bill_accepted_count = counts['accepted']

    @api.depends('address', 'memo', 'coin_code', 'coin_amount', 'bill_amount', 'move_id', 'state')
    def _compute_fingerprint(self):
        """What the approver sees. The approval is refused if it changed in the meantime."""
        for payout in self:
            content = json.dumps([
                payout.move_id.id, payout.address, payout.network, payout.memo or '', payout.coin_code,
                f'{payout.coin_amount:.6f}', f'{payout.bill_amount:.6f}', payout.state,
            ])
            payout.fingerprint = hashlib.sha256(content.encode()).hexdigest()

    def _get_blocking_anomalies(self):
        return self.sudo().anomaly_ids.filtered(lambda a: a.state == 'open' and a.severity == 'blocking')

    def _get_dollar_value(self):
        self.ensure_one()
        dollar = self.env.ref('base.USD')
        return self.currency_id._convert(
            self.bill_amount, dollar, self.company_id, fields.Date.context_today(self), round=False,
        )

    def _log(self, text):
        for payout in self:
            payout.sudo().message_post(body=text, author_id=self.env.user.partner_id.id)
            payout.move_id.sudo().message_post(
                body=self.env._("Stablecoin payout %(name)s: %(text)s", name=payout.name, text=text),
                author_id=self.env.user.partner_id.id,
            )

    def _get_client(self):
        self.ensure_one()
        payout = self.sudo()
        return payout.company_id._krafikov_get_nowpayments_client(payout.simulated, {
            'id': payout.withdrawal_reference, 'address': payout.address, 'currency': payout.coin_code,
            'amount': f'{payout.coin_amount:.6f}', 'extra_id': payout.memo or None,
            'unique_external_id': payout.external_id,
            'status': 'FINISHED' if payout.confirmed_by_id else 'CREATING',
        })

    @api.model
    def _commit(self):
        """Store the present state for good, before or after something happened outside of the database."""
        if not modules.module.current_test and self.pool.ready:
            self.env.cr.commit()

    # -------------------------------------------------------------------------
    # Preparation
    # -------------------------------------------------------------------------

    @api.model
    def _check_bill(self, move):
        """Check that a bill can be paid in stablecoins at all."""
        if move.company_id.sudo().krafikov_nowpayments_mode == 'off':
            raise UserError(self.env._("Stablecoin payouts are switched off in the settings."))
        if move.move_type != 'in_invoice' or move.state != 'posted':
            raise UserError(self.env._("Only a posted vendor bill can be paid."))
        if move.payment_state == 'blocked':
            raise UserError(self.env._("The payment of this bill is blocked."))
        if move.currency_id.compare_amounts(move.amount_residual, 0) <= 0:
            raise UserError(self.env._("Nothing is left to pay on this bill."))

    @api.model
    def _check_wallet(self, move, wallet, coin):
        if wallet.partner_id != move.commercial_partner_id:
            raise UserError(self.env._("The wallet does not belong to the vendor of the bill."))
        if not wallet.active or not wallet.verified:
            raise UserError(self.env._("The wallet must be verified with the vendor first."))
        if wallet.network != coin.network:
            raise UserError(self.env._("The wallet and the coin are on different networks. The money would be lost."))

    @api.model
    def _prepare(self, move, wallet, coin, printed=None):
        """Create a payout for everything that is left to pay on a bill. Nothing is requested yet.

        :param dict printed: ``address``, ``network`` and ``memo`` that a person read on the invoice
        """
        printed = printed or {}
        move.check_access('write')
        if not self.env.user.has_group('account.group_account_invoice'):
            raise AccessError(self.env._("You cannot prepare payouts."))
        source = move.sudo()
        self._check_bill(source)
        self._check_wallet(source, wallet.sudo(), coin.sudo())
        source.lock_for_update()
        earlier = self.sudo().search([('move_id', '=', source.id)])
        if earlier.filtered(lambda payout: payout.state not in FINAL_STATES):
            raise UserError(self.env._("Another payout of this bill is not finished yet."))
        if earlier.filtered(lambda payout: payout.state == 'finished' and not payout.simulated and not payout.payment_id):
            raise UserError(self.env._(
                "The bill was already paid in stablecoins, but the payment is not entered in Odoo. Register it by hand.",
            ))
        payout = self.sudo().create({
            'name': self.env['ir.sequence'].sudo().next_by_code('krafikov.stablecoin.payout'),
            'move_id': source.id,
            'partner_id': source.commercial_partner_id.id,
            'bill_amount': source.amount_residual,
            'wallet_id': wallet.id,
            'address': wallet.address,
            'memo': wallet.memo,
            'printed_address': clean_address(printed.get('address') or '') or False,
            'printed_network': printed.get('network') or False,
            'printed_memo': (printed.get('memo') or '').strip() or False,
            'coin_id': coin.id,
            'coin_code': coin.code,
            'simulated': source.company_id.krafikov_nowpayments_mode != 'live',
            'external_id': uuid.uuid4().hex,
            'prepared_by_id': self.env.uid,
        }).with_env(self.env)
        payout._update_quote()
        payout._refresh_checks()
        payout._log(self.env._(
            "Prepared: %(amount)s %(coin)s to %(address)s", amount=f'{payout.coin_amount:.6f}', coin=coin.name,
            address=payout.address,
        ))
        payout._schedule_activity()
        return payout

    def _update_quote(self):
        self.ensure_one()
        payout = self.sudo()
        client = payout._get_client()
        amount, currency = (
            (payout._get_dollar_value(), 'USD') if payout.simulated
            else (f'{payout.bill_amount:.{payout.currency_id.decimal_places}f}', payout.currency_id.name)
        )
        try:
            coin_amount = client.get_estimate(amount, currency, payout.coin_code)
            fee = client.get_fee(coin_amount, payout.coin_code)
        except PayoutError as error:
            raise UserError(self.env._("No quote: %s", error)) from error
        if coin_amount <= 0:
            raise UserError(self.env._("No quote: %s", coin_amount))
        payout.write({
            'coin_amount': float(coin_amount), 'fee_estimate': float(fee), 'quoted_on': fields.Datetime.now(),
        })

    def _refresh_checks(self):
        """Run the checks.

        :return: anomalies that were not there before
        """
        self.ensure_one()
        payout = self.sudo()
        return payout.anomaly_ids._synchronize(
            payout, self.env['krafikov.stablecoin.payout.rules'].sudo()._evaluate(payout),
        )

    def _schedule_activity(self):
        """Ask one payout approver to look at the payout."""
        for payout in self.sudo():
            company = payout.company_id
            approvers = self.env.ref('krafikov_account_bill_nowpayments.group_payout_approver').sudo() \
                .all_user_ids.filtered(lambda user, company=company: (
                    user.active and not user.share and not user._is_superuser() and company in user.company_ids
                )).sorted('id')
            if company.krafikov_payout_separate_approver:
                approvers -= payout.prepared_by_id
            if approvers and not payout.activity_ids:
                payout.activity_schedule(
                    'krafikov_account_bill_nowpayments.mail_activity_type_payout', user_id=approvers[0].id,
                )

    def _close_activities(self):
        self.sudo().activity_unlink(['krafikov_account_bill_nowpayments.mail_activity_type_payout'])

    def _warn(self, text):
        """Store a problem that a person must look at."""
        self.ensure_one()
        payout = self.sudo()
        if payout.note != text:
            payout.note = text
            payout._log(text)
        payout._schedule_activity()

    # -------------------------------------------------------------------------
    # Approval
    # -------------------------------------------------------------------------

    def _check_approver(self):
        """Only a real person with the right to approve. Scheduled jobs run as the superuser."""
        self.ensure_one()
        self.check_access('read')
        if self.env.uid == SUPERUSER_ID or not self.env.user.has_group(
            'krafikov_account_bill_nowpayments.group_payout_approver',
        ):
            raise AccessError(self.env._("Only a payout approver can do this."))
        payout = self.sudo()
        if payout.company_id.krafikov_payout_separate_approver and payout.prepared_by_id == self.env.user:
            raise UserError(self.env._("You prepared this payout. Another person must approve it."))

    def _check_unchanged(self):
        """Check that everything the payout was prepared for is still true."""
        payout = self.sudo()
        move, wallet, company = payout.move_id, payout.wallet_id, payout.company_id
        self._check_bill(move)
        self._check_wallet(move, wallet, payout.coin_id)
        if (
            address_key(wallet.address) != address_key(payout.address)
            or (wallet.memo or '') != (payout.memo or '')
            or payout.coin_id.code != payout.coin_code
            or move.commercial_partner_id != payout.partner_id
            or move.currency_id.compare_amounts(move.amount_residual, payout.bill_amount)
        ):
            raise UserError(self.env._("The bill or the wallet has changed. Cancel this payout and prepare a new one."))
        if payout.simulated != (company.krafikov_nowpayments_mode != 'live'):
            raise UserError(self.env._(
                "The settings changed between simulation and live. Cancel this payout and prepare a new one.",
            ))

    def _check_limits(self):
        payout = self.sudo()
        company = payout.company_id
        today = fields.Date.context_today(payout)

        def value(record):
            return record.currency_id._convert(record.bill_amount, company.currency_id, company, today)

        amount = value(payout)
        if company.krafikov_payout_limit and amount > company.krafikov_payout_limit:
            raise UserError(self.env._(
                "The payout is above the limit of %s per payout.", company.currency_id.format(company.krafikov_payout_limit),
            ))
        others = self.sudo().search([
            ('company_id', '=', company.id),
            ('simulated', '=', payout.simulated),
            ('state', 'in', SPENDING_STATES),
            ('approved_on', '>=', fields.Datetime.now() - timedelta(days=1)),
            ('id', '!=', payout.id),
        ])
        if company.krafikov_payout_day_limit and amount + sum(map(value, others)) > company.krafikov_payout_day_limit:
            raise UserError(self.env._(
                "With this payout, the limit of %s within 24 hours would be exceeded.",
                company.currency_id.format(company.krafikov_payout_day_limit),
            ))

    def _lock_company(self):
        """Let approvals of a company wait for each other.

        Otherwise two duplicates that are approved at the same moment would not see each other.
        """
        self.env.cr.execute(SQL(
            "SELECT pg_advisory_xact_lock(hashtext('krafikov_stablecoin_payout'), %s)", self.sudo().company_id.id,
        ))

    def _check_again(self):
        """Run the checks once more.

        :return: an action that shows a message if the approver has not seen all anomalies yet
        """
        if self._refresh_checks().filtered(lambda anomaly: anomaly.severity == 'blocking'):
            return self._notify(
                'warning', self.env._("Stopped"), self.env._("A new anomaly was found. Check it, then try again."),
            )
        if blocking := self._get_blocking_anomalies():
            raise UserError(self.env._(
                "Blocking anomalies are open:\n%s\n\nAccept each of them with a reason, or cancel the payout.",
                '\n'.join(f'- {anomaly.message}' for anomaly in blocking),
            ))
        return None

    def _notify(self, kind, title, message):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': kind, 'title': title, 'message': message, 'sticky': kind == 'danger',
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_refresh_quote(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('account.group_account_invoice'):
            raise AccessError(self.env._("You cannot prepare payouts."))
        if self.state != 'to_approve':
            raise UserError(self.env._("This payout is not waiting for an approval."))
        self.sudo().lock_for_update()
        self._update_quote()
        self._refresh_checks()

    def action_approve(self):
        """Approve the payout as the user sees it, and request it at NOWPayments.

        Nothing is sent yet: NOWPayments waits for the code of the second factor.
        """
        self.ensure_one()
        self._check_approver()
        self._lock_company()
        payout = self.sudo()
        payout.lock_for_update()
        payout.invalidate_recordset()
        if payout.state != 'to_approve':
            raise UserError(self.env._("This payout is not waiting for an approval."))
        if self.env.context.get('krafikov_seen_fingerprint') != payout.fingerprint:
            raise UserError(self.env._("The payout has changed since you opened it. Reload the page and check it again."))
        self._check_unchanged()
        if payout.quoted_on < fields.Datetime.now() - timedelta(minutes=payout.company_id.krafikov_payout_quote_minutes):
            raise UserError(self.env._("The quote is too old. Update it and check the amount again."))
        self._check_limits()
        if action := self._check_again():
            return action
        client = payout._get_client()
        amount = to_amount(f'{payout.coin_amount:.6f}')
        try:
            client.check_payout(payout.address, payout.memo, payout.coin_code, amount, to_amount(payout.fee_estimate))
        except PayoutError as error:
            raise UserError(str(error)) from error
        payout.write({
            'state': 'sending',
            'approved_by_id': self.env.uid,
            'approved_on': fields.Datetime.now(),
            'requested_on': fields.Datetime.now(),
            'note': False,
        })
        self._log(self.env._(
            "Approved: %(amount)s %(coin)s to %(address)s", amount=amount, coin=payout.coin_id.name, address=payout.address,
        ))
        self._close_activities()
        # From here on, a crash must not make Odoo forget that a request may have left.
        self._commit()
        try:
            answer = client.create_payout(
                payout.address, payout.memo, payout.coin_code, amount, payout.external_id, payout.name,
            )
            self._take_over(answer.get('id'), self._find_withdrawal(answer))
        except PayoutRefusedError as error:
            payout.write({'state': 'to_approve', 'approved_by_id': False, 'approved_on': False})
            self._warn(str(error))
            self._commit()
            return self._notify('danger', self.env._("Not requested"), str(error))
        except PayoutUncertainError as error:
            payout.state = 'unknown'
            self._warn(self.env._("%s It is unclear whether the payout was requested. Do not pay the bill in another way.", error))
            self._commit()
            return self._notify('danger', self.env._("Unclear"), payout.note)
        self._commit()
        return self.action_enter_code()

    def _find_withdrawal(self, answer):
        """Return our withdrawal from an answer about a batch, which always contains exactly one."""
        withdrawals = answer.get('withdrawals')
        if not isinstance(withdrawals, list) or len(withdrawals) != 1 or not isinstance(withdrawals[0], dict):
            raise PayoutUncertainError("NOWPayments gave an unexpected answer.")
        return withdrawals[0]

    def _check_withdrawal(self, withdrawal):
        """Make sure that NOWPayments pays what was approved.

        :raise PayoutUncertainError: if anything differs
        """
        payout = self.sudo()
        if (
            address_key(str(withdrawal.get('address') or '')) != address_key(payout.address)
            or str(withdrawal.get('currency') or '').lower() != payout.coin_code
            or to_amount(withdrawal.get('amount')) != to_amount(f'{payout.coin_amount:.6f}')
            or str(withdrawal.get('extra_id') or '') != (payout.memo or '')
        ):
            raise PayoutUncertainError(self.env._(
                "NOWPayments reports another address, coin or amount than approved. Do not enter a code, and contact "
                "NOWPayments.",
            ))

    def _take_over(self, batch_reference, withdrawal):
        """Store the references of a requested payout after comparing it with the approval."""
        self._check_withdrawal(withdrawal)
        batch_reference = str(batch_reference or '')
        # It becomes a part of addresses.
        if not re.fullmatch(r'[\w-]{1,64}', batch_reference):
            raise PayoutUncertainError("NOWPayments gave an unexpected answer.")
        self.sudo().write({
            'state': 'code',
            'batch_reference': batch_reference,
            'withdrawal_reference': str(withdrawal.get('id') or ''),
            'note': False,
        })

    # -------------------------------------------------------------------------
    # Confirmation with the second factor
    # -------------------------------------------------------------------------

    def action_enter_code(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Confirm the Payout"),
            'res_model': 'krafikov.stablecoin.payout.confirm',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_payout_id': self.id},
        }

    def _confirm(self, code):
        """Release the money. This is the last moment to stop, so everything is checked once more."""
        self.ensure_one()
        self._check_approver()
        code = ''.join((code or '').split())
        if not re.fullmatch(r'[0-9]{6}', code):
            raise UserError(self.env._("The code has 6 digits."))
        self._lock_company()
        payout = self.sudo()
        payout.lock_for_update()
        payout.invalidate_recordset()
        if payout.state != 'code':
            raise UserError(self.env._("This payout is not waiting for a code."))
        if payout.code_attempts >= MAX_CODE_ATTEMPTS:
            raise UserError(self.env._(
                "Too many wrong codes. NOWPayments rejects the payout one hour after it was requested.",
            ))
        self._check_unchanged()
        if action := self._check_again():
            return action
        client = payout._get_client()
        try:
            self._check_withdrawal(self._find_withdrawal(client.get_payout(payout.batch_reference)))
        except PayoutError as error:
            raise UserError(str(error)) from error
        try:
            client.confirm_payout(payout.batch_reference, code)
        except PayoutRefusedError as error:
            payout.code_attempts += 1
            self._log(self.env._("The code was not accepted. %s", error))
            self._commit()
            return self._notify('danger', self.env._("The code was not accepted"), str(error))
        except PayoutUncertainError as error:
            # The code may have been accepted. The next status update shows it.
            self._warn(str(error))
        payout.write({'state': 'processing', 'confirmed_by_id': self.env.uid})
        self._log(self.env._("Confirmed with the code. NOWPayments sends the money."))
        self._commit()
        self._trigger_refresh()
        return {'type': 'ir.actions.act_window_close'}

    # -------------------------------------------------------------------------
    # Status
    # -------------------------------------------------------------------------

    @api.model
    def _trigger_refresh(self):
        self.env.ref('krafikov_account_bill_nowpayments.ir_cron_refresh_payouts').sudo()._trigger(
            fields.Datetime.now() + timedelta(minutes=1),
        )

    @api.model
    def _cron_refresh(self):
        payouts = self.search([('state', 'in', ('sending', 'unknown', *POLLED_STATES))], order='id')
        for payout in payouts:
            try:
                payout.lock_for_update()
            except LockError:
                continue
            payout.invalidate_recordset()
            try:
                with self.env.cr.savepoint():
                    payout._refresh_status()
            except Exception:
                _logger.exception("The status of payout %s could not be updated", payout.id)
            self._commit()

    def action_refresh_status(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('account.group_account_invoice'):
            raise AccessError(self.env._("You cannot update payouts."))
        payout = self.sudo()
        payout.lock_for_update()
        payout.invalidate_recordset()
        payout._refresh_status()

    def _refresh_status(self):
        """Ask NOWPayments for the present status. Needs superuser rights."""
        self.ensure_one()
        if self.state == 'sending' and self.requested_on < fields.Datetime.now() - timedelta(minutes=SENDING_MINUTES):
            # The server was stopped while it waited for the answer.
            self.state = 'unknown'
            self._warn(self.env._("It is unclear whether the payout was requested. Do not pay the bill in another way."))
        if self.state == 'unknown':
            self._look_up()
        elif self.state in POLLED_STATES:
            try:
                withdrawal = self._find_withdrawal(self._get_client().get_payout(self.batch_reference))
                self._check_withdrawal(withdrawal)
            except PayoutError as error:
                self._warn(str(error))
                return
            self._apply_status(withdrawal)

    def _look_up(self):
        """Search for a payout whose request had no clear answer.

        :return: whether the search worked and found nothing
        """
        try:
            withdrawal = self._get_client().find_payout(
                self.external_id, fields.Date.to_date(self.requested_on) - timedelta(days=1),
            )
            if withdrawal is None:
                return True
            if str(withdrawal.get('status') or '').lower() != 'rejected':
                self._take_over(withdrawal.get('batch_withdrawal_id'), withdrawal)
        except PayoutError as error:
            self._warn(str(error))
            return False
        self._log(self.env._("The payout was found at NOWPayments."))
        self._apply_status(withdrawal)
        return False

    def _apply_status(self, withdrawal):
        status = str(withdrawal.get('status') or '').lower()
        values = {
            'transaction_hash': str(withdrawal.get('hash') or '') or False,
            'fee': str(withdrawal.get('fee') or '') or False,
        }
        if status == 'creating':
            # Still without a valid code, also if the answer to the code was unclear.
            values['state'] = 'code'
        elif status in ('waiting', 'processing', 'sending'):
            values['state'] = 'processing'
        elif status in ('failed', 'rejected', 'finished'):
            values['state'] = status
        else:
            self._warn(self.env._("NOWPayments reports an unknown status: %s", status[:50]))
            return
        changed = values['state'] != self.state
        if changed and values['state'] == 'finished':
            values['finished_on'] = fields.Datetime.now()
        self.write(values)
        if not changed:
            return
        if status == 'failed':
            self._warn(self.env._(
                "NOWPayments could not send the payout, but may still do so. Do not pay the bill in another way, and "
                "ask the support of NOWPayments. %s", str(withdrawal.get('error') or '')[:200],
            ))
        elif status == 'rejected':
            self._close_activities()
            self._log(self.env._("Rejected by NOWPayments. Nothing was sent. %s", str(withdrawal.get('error') or '')[:200]))
        elif status == 'finished':
            self.note = False
            self._close_activities()
            self._finish()

    def _finish(self):
        """Enter the payment of the bill after the money was sent."""
        if self.simulated:
            self._log(self.env._("Simulation finished. No money was sent, and the bill stays unpaid."))
            return
        self._log(self.env._("Sent. Transaction %s", self.transaction_hash or '-'))
        move = self.move_id
        journal = self.company_id.krafikov_nowpayments_journal_id
        if not journal or move.state != 'posted' or move.currency_id.compare_amounts(move.amount_residual, self.bill_amount):
            self._warn(self.env._(
                "The money was sent, but the payment could not be entered: the journal is missing in the settings or "
                "the bill has changed. Register the payment by hand.",
            ))
            return
        try:
            with self.env.cr.savepoint():
                payments = self.env['account.payment.register'].with_company(self.company_id).with_context(
                    active_model='account.move', active_ids=move.ids,
                ).create({
                    'journal_id': journal.id,
                    'currency_id': self.currency_id.id,
                    'amount': self.bill_amount,
                    'payment_date': fields.Date.context_today(self),
                    'communication': ' '.join(filter(None, [move.ref, self.name, self.transaction_hash])),
                    'payment_difference_handling': 'open',
                })._create_payments()
                self.payment_id = payments[:1]
        except UserError as error:
            self._warn(self.env._("The money was sent, but the payment could not be entered: %s Register it by hand.", error))

    # -------------------------------------------------------------------------
    # End without a payment
    # -------------------------------------------------------------------------

    def action_cancel(self):
        """Cancel a payout that was not requested yet, or that certainly never arrived at NOWPayments."""
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('account.group_account_invoice'):
            raise AccessError(self.env._("You cannot cancel payouts."))
        payout = self.sudo()
        payout.lock_for_update()
        payout.invalidate_recordset()
        if payout.state == 'unknown':
            self._check_approver()
            if payout.requested_on > fields.Datetime.now() - timedelta(hours=UNKNOWN_HOURS):
                raise UserError(self.env._(
                    "Wait until %s hours after the request. By then, NOWPayments has rejected every payout that was not "
                    "confirmed.", UNKNOWN_HOURS,
                ))
            if not payout._look_up():
                return self._notify(
                    'warning', self.env._("Not cancelled"),
                    payout.note or self.env._("The payout was found at NOWPayments."),
                )
        elif payout.state != 'to_approve' and not (payout.simulated and payout.state == 'code'):
            raise UserError(self.env._(
                "This payout is already at NOWPayments. Without the code, it is rejected there after one hour.",
            ))
        payout.write({'state': 'cancelled', 'note': False})
        self._close_activities()
        self._log(self.env._("Cancelled. Nothing was sent."))
        return None
