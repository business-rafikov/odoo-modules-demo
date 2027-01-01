import hashlib
import json

from markupsafe import Markup

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.krafikov_account_bill_agent.models.krafikov_bill_agent_finding import (
    SEVERITIES,
    SEVERITY_ORDER,
)
from odoo.addons.krafikov_account_bill_agent.models.res_company import FLAGS

INTERNAL_GROUPS = 'account.group_account_readonly,account.group_account_invoice'
DOCUMENT_TYPES = ('application/pdf', 'image/jpeg', 'image/png')
# Only code with superuser rights writes these fields, after it has checked who asks.
PROTECTED_FIELDS = frozenset({
    'krafikov_approval_state',
    'krafikov_approved_by_id',
    'krafikov_approved_on',
    'krafikov_approval_fingerprint',
    'krafikov_run_id',
    'krafikov_severity',
    'krafikov_flag',
})
CHECKED_FIELDS = frozenset({
    'move_type', 'partner_id', 'partner_bank_id', 'ref', 'invoice_date', 'invoice_date_due', 'date',
    'invoice_payment_term_id', 'payment_reference', 'currency_id', 'invoice_currency_rate', 'fiscal_position_id',
    'journal_id', 'line_ids', 'invoice_line_ids', 'tax_totals', 'document_tax_mode',
})
# Key in the cache of the database cursor, which no caller from outside can reach, unlike the context.
POSTING_KEY = 'krafikov_bill_agent_posting'


class AccountMove(models.Model):
    _inherit = 'account.move'

    krafikov_approval_state = fields.Selection(
        selection=[('to_approve', "Waiting for approval"), ('approved', "Approved"), ('rejected', "Rejected")],
        string="Approval",
        help="Set for bills that need the approval of a person before they can be posted.",
        readonly=True,
        copy=False,
        index='btree_not_null',
        groups=INTERNAL_GROUPS,
    )
    krafikov_approved_by_id = fields.Many2one(
        'res.users', string="Approved By", readonly=True, copy=False, groups=INTERNAL_GROUPS,
    )
    krafikov_approved_on = fields.Datetime(string="Approved On", readonly=True, copy=False, groups=INTERNAL_GROUPS)
    krafikov_approval_fingerprint = fields.Char(readonly=True, copy=False, groups=INTERNAL_GROUPS)
    krafikov_run_id = fields.Many2one(
        'krafikov.bill.agent.run',
        string="Latest Agent Run",
        readonly=True,
        copy=False,
        index='btree_not_null',
        ondelete='set null',
        groups=INTERNAL_GROUPS,
    )
    krafikov_run_state = fields.Selection(related='krafikov_run_id.state', string="Agent", groups=INTERNAL_GROUPS)
    krafikov_severity = fields.Selection(
        SEVERITIES, string="Anomalies", readonly=True, copy=False, groups=INTERNAL_GROUPS,
        help="Highest severity among the open anomalies.",
    )
    krafikov_flag = fields.Selection(
        FLAGS, string="Flag", readonly=True, copy=False, index='btree_not_null', groups=INTERNAL_GROUPS,
        help="Set automatically from the severity and number of open anomalies and the total of the bill. "
             "The rules are in the settings of the bill agent.",
    )
    krafikov_fingerprint = fields.Char(compute='_compute_krafikov_fingerprint', groups=INTERNAL_GROUPS)
    krafikov_approval_outdated = fields.Boolean(compute='_compute_krafikov_fingerprint', groups=INTERNAL_GROUPS)
    krafikov_panel = fields.Json(
        string="Bill Agent", compute='_compute_krafikov_panel', groups=INTERNAL_GROUPS,
    )

    # -------------------------------------------------------------------------
    # Computed fields
    # -------------------------------------------------------------------------

    @api.depends(
        'krafikov_approval_state', 'krafikov_approval_fingerprint', 'move_type', 'partner_id', 'ref', 'date',
        'invoice_date', 'invoice_date_due', 'payment_reference', 'currency_id', 'invoice_currency_rate',
        'partner_bank_id.sanitized_account_number', 'journal_id', 'fiscal_position_id', 'amount_total', 'amount_tax',
        'invoice_line_ids.name', 'invoice_line_ids.product_id', 'invoice_line_ids.quantity',
        'invoice_line_ids.price_unit', 'invoice_line_ids.discount', 'invoice_line_ids.tax_ids',
        'invoice_line_ids.account_id', 'invoice_line_ids.analytic_distribution', 'invoice_line_ids.price_total',
        'invoice_line_ids.product_uom_id',
    )
    def _compute_krafikov_fingerprint(self):
        for move in self:
            covered = move.sudo().krafikov_approval_state
            move.krafikov_fingerprint = move.sudo()._krafikov_get_fingerprint() if covered else False
            move.krafikov_approval_outdated = (
                covered == 'approved'
                and move.state == 'draft'
                and move.krafikov_fingerprint != move.sudo().krafikov_approval_fingerprint
            )

    def _krafikov_get_fingerprint_values(self):
        """Return everything an approval covers. Other modules can add values."""
        self.ensure_one()
        return {
            'type': self.move_type,
            'company': self.company_id.id,
            'journal': self.journal_id.id,
            'vendor': self.partner_id.id,
            'reference': self.ref or '',
            'dates': [self.date, self.invoice_date, self.invoice_date_due],
            'payment_reference': self.payment_reference or '',
            'currency': self.currency_id.id,
            'rate': round(self.invoice_currency_rate, 6),
            'bank_account': [self.partner_bank_id.id, self.partner_bank_id.sanitized_account_number or ''],
            'fiscal_position': self.fiscal_position_id.id,
            'amounts': [f'{amount:.6f}' for amount in (self.amount_untaxed, self.amount_tax, self.amount_total)],
            'lines': sorted([
                line.display_type or '',
                line.name or '',
                line.product_id.id or 0,
                line.product_uom_id.id or 0,
                *(f'{value:.6f}' for value in (line.quantity, line.price_unit, line.discount, line.price_total)),
                sorted(line.tax_ids.ids),
                line.account_id.id or 0,
                json.dumps(line.analytic_distribution or {}, sort_keys=True),
            ] for line in self.invoice_line_ids),
        }

    def _krafikov_get_fingerprint(self):
        content = json.dumps(self._krafikov_get_fingerprint_values(), sort_keys=True, default=str)
        return hashlib.sha256(content.encode()).hexdigest()

    @api.depends('krafikov_approval_state', 'krafikov_approval_outdated', 'krafikov_run_id.state')
    def _compute_hide_post_button(self):
        super()._compute_hide_post_button()
        for move in self:
            covered = move.sudo().krafikov_approval_state
            if covered and (covered != 'approved' or move.sudo().krafikov_approval_outdated):
                move.hide_post_button = True

    @api.depends(
        'state', 'krafikov_approval_state', 'krafikov_approval_outdated', 'krafikov_run_id.state',
        'krafikov_run_id.anomaly_ids.state', 'krafikov_severity', 'krafikov_flag',
    )
    @api.depends_context('uid', 'lang')
    def _compute_krafikov_panel(self):
        Anomaly = self.env['krafikov.bill.agent.anomaly']
        labels = {
            name: dict(Anomaly._fields[name]._description_selection(self.env))
            for name in ('code', 'severity', 'state', 'source')
        }
        flags = dict(self._fields['krafikov_flag']._description_selection(self.env))
        for move in self:
            source = move.sudo()
            run = source.krafikov_run_id
            if not source.krafikov_approval_state:
                move.krafikov_panel = False
                continue
            anomalies = run.anomaly_ids.sorted(lambda a: (a.state != 'open', -a.severity_order, a.id))
            opened = anomalies.filtered(lambda a: a.state == 'open')
            move.krafikov_panel = {
                'run_state': run.state or False,
                'note': run.note or False,
                'approval': 'outdated' if source.krafikov_approval_outdated else source.krafikov_approval_state,
                'approved_by': source.krafikov_approved_by_id.name or False,
                'severity': source.krafikov_severity or False,
                'flag': source.krafikov_flag or False,
                'flag_label': flags.get(source.krafikov_flag, False),
                'open_count': len(opened),
                'blocking_count': len(opened.filtered(lambda a: a.severity == 'blocking')),
                'can_accept': move.state == 'draft' and move._krafikov_user_can_approve(),
                'anomalies': [{
                    'id': anomaly.id,
                    'severity': anomaly.severity,
                    'state': anomaly.state,
                    'message': anomaly.message,
                    'evidence': anomaly.evidence or [],
                    'reason': anomaly.reason or False,
                    'resolved_by': anomaly.resolved_by_id.name or False,
                    **{f'{name}_label': labels[name].get(anomaly[name]) for name in labels},
                } for anomaly in anomalies],
            }

    # -------------------------------------------------------------------------
    # Guard: nothing is posted without an approval
    # -------------------------------------------------------------------------

    def _krafikov_covered(self):
        """Return the bills that need an approval."""
        return self.filtered(lambda move: move.sudo().krafikov_approval_state)

    def _krafikov_check_can_post(self):
        for move in self.sudo():
            name = move.ref or move.display_name
            if move.krafikov_run_id.state in ('queued', 'running'):
                raise UserError(self.env._("The bill agent has not finished reading %s yet.", name))
            if move.krafikov_approval_state != 'approved':
                raise UserError(self.env._("%s must be approved before it can be posted.", name))
            if move.krafikov_approval_fingerprint != move._krafikov_get_fingerprint():
                raise UserError(self.env._("%s was changed after its approval and must be approved again.", name))
            if move._krafikov_get_blocking_anomalies():
                raise UserError(self.env._("%s has an open blocking anomaly.", name))

    def _krafikov_can_post(self):
        try:
            self._krafikov_check_can_post()
        except UserError:
            return False
        return True

    def _krafikov_check_protected(self, vals_list):
        if self.env.su:
            return
        names = {name for vals in vals_list for name in vals}
        names |= {key.removeprefix('default_') for key in self.env.context if key.startswith('default_')}
        if names & PROTECTED_FIELDS:
            raise AccessError(self.env._("The approval of a bill can only be changed with the buttons on the bill."))

    def _post(self, soft=True):
        covered = self._krafikov_covered()
        if not covered:
            return super()._post(soft=soft)
        if self.env.context.get('krafikov_skip_unapproved'):
            # Set by the scheduled posting. It can only reduce what is posted, never add to it.
            waiting = covered.filtered(lambda move: not move._krafikov_can_post())
            allowed = (self - waiting).with_context(krafikov_skip_unapproved=False)
            return allowed._post(soft=soft) if allowed else self.browse()
        covered._krafikov_check_can_post()
        # Posting itself adjusts the bill, for example its accounting date. That must not count as a change.
        posting = self.env.cr.cache.setdefault(POSTING_KEY, set())
        added = set(covered.ids) - posting
        posting |= added
        try:
            posted = super()._post(soft=soft)
            # The database is written when it is flushed, which must happen while the bills are marked.
            covered.flush_recordset()
        finally:
            posting -= added
        covered.filtered(lambda move: move.state == 'posted')._krafikov_close_activities()
        return posted

    @api.model_create_multi
    def create(self, vals_list):
        self._krafikov_check_protected(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        self._krafikov_check_protected([vals])
        if not vals or vals.keys() <= PROTECTED_FIELDS:
            return super().write(vals)
        posting = self.env.cr.cache.get(POSTING_KEY, ())
        covered = self._krafikov_covered().filtered(lambda move: move.id not in posting)
        if vals.get('state') == 'posted':
            covered.filtered(lambda move: move.state != 'posted')._krafikov_check_can_post()
        reopened = covered.filtered(lambda move: move.state == 'posted') if vals.get('state') == 'draft' else self.browse()
        result = super().write(vals)
        if reopened:
            reopened._krafikov_require_approval()
        if vals.get('state') == 'cancel':
            covered._krafikov_close_activities()
        if vals.keys() & CHECKED_FIELDS and not self.env.context.get('krafikov_skip_refresh'):
            drafts = covered.filtered(lambda move: move.state == 'draft')
            drafts._krafikov_revoke_outdated_approval()
            drafts.filtered(
                lambda move: move.sudo().krafikov_run_id.state not in ('queued', 'running'),
            )._krafikov_refresh_checks()
        return result

    def copy(self, default=None):
        """A copy of a covered bill, for example the next one of a recurring bill, needs its own approval."""
        copies = super().copy(default)
        for move, copy in zip(self, copies, strict=True):
            if move._krafikov_covered() and copy.is_purchase_document(include_receipts=True):
                copy._krafikov_start_checks()
        return copies

    def _autopost_draft_entries(self, batch_size=100):
        """Let scheduled and recurring bills wait for their approval.

        Otherwise Odoo would switch off their automatic posting, and with it their recurrence, after one attempt.
        """
        super(AccountMove, self.with_context(krafikov_skip_unapproved=True))._autopost_draft_entries(batch_size=batch_size)

    def _autopost_bill(self):
        if not self._krafikov_covered():
            super()._autopost_bill()

    # -------------------------------------------------------------------------
    # Intake
    # -------------------------------------------------------------------------

    def _get_edi_decoder(self, file_data, new=False):
        decoder = super()._get_edi_decoder(file_data, new=new)
        if decoder and decoder.get('priority', 0) > 0:
            # A real electronic invoice is exact and free, so it always wins.
            return decoder
        move_type = self.move_type or self.env.context.get('default_move_type')
        company = self.company_id or self.env.company
        if (
            move_type not in self.get_purchase_types()
            or not company.krafikov_bill_agent_enabled
            or file_data['mimetype'] not in DOCUMENT_TYPES
            or not file_data.get('attachment')
        ):
            return decoder
        # A PDF is a better source than an image, which may be a logo.
        return {
            'priority': 2 if file_data['mimetype'] == 'application/pdf' else 1,
            'decoder': type(self)._krafikov_decode_with_agent,
        }

    def _krafikov_decode_with_agent(self, file_data, new=False):
        """Put the document into the queue of the agent. Called by Odoo's import of documents."""
        self.ensure_one()
        if self.state != 'draft' or self.invoice_line_ids:
            return self.env._("The bill already contains lines.")
        self._krafikov_queue_agent(file_data['attachment'])
        return None

    def _extend_with_attachments(self, files_data, new=False):
        result = super()._extend_with_attachments(files_data, new=new)
        if (
            result
            and self.company_id.krafikov_bill_cover_einvoices
            and self.state == 'draft'
            and self.is_purchase_document()
            and self.sudo().krafikov_run_id.state not in ('queued', 'running')
        ):
            self._krafikov_start_checks(self.import_source_attachment_id)
        return result

    def action_reload_imported_data(self):
        if self.sudo().krafikov_run_id.state in ('queued', 'running'):
            raise UserError(self.env._("The bill agent is still reading the document."))
        return super().action_reload_imported_data()

    def _krafikov_create_run(self, attachment, **values):
        self.ensure_one()
        self.env['krafikov.bill.agent.run'].sudo().search([
            ('move_id', '=', self.id), ('state', 'in', ('queued', 'running')),
        ]).state = 'cancelled'
        user = self.env.user
        return self.env['krafikov.bill.agent.run'].sudo().create({
            'move_id': self.id,
            'attachment_id': attachment.id if attachment else False,
            'requested_by_id': user.id if user._is_internal() and not user._is_superuser() else False,
            **values,
        })

    def _krafikov_queue_agent(self, attachment, **values):
        """Let the agent read the document in the background."""
        run = self._krafikov_create_run(attachment, **values)
        self._krafikov_require_approval(run)
        run._trigger_worker()
        return run

    def _krafikov_start_checks(self, attachment=None):
        """Cover a bill that the agent did not read: run the checks and ask for an approval."""
        run = self._krafikov_create_run(attachment, kind='checks', state='done', finished_on=fields.Datetime.now())
        self._krafikov_require_approval(run)
        self._krafikov_refresh_checks()
        self._krafikov_schedule_approval()
        return run

    def _krafikov_write_protected(self, **values):
        self.sudo().with_context(skip_is_manually_modified=True).write(values)

    def _krafikov_require_approval(self, run=None):
        values = {
            'krafikov_approval_state': 'to_approve',
            'krafikov_approved_by_id': False,
            'krafikov_approved_on': False,
            'krafikov_approval_fingerprint': False,
        }
        if run:
            values['krafikov_run_id'] = run.id
            values['krafikov_severity'] = False
            values['krafikov_flag'] = False
        self._krafikov_write_protected(**values)

    # -------------------------------------------------------------------------
    # Checks
    # -------------------------------------------------------------------------

    def _krafikov_get_blocking_anomalies(self):
        return self.sudo().krafikov_run_id.anomaly_ids.filtered(
            lambda anomaly: anomaly.state == 'open' and anomaly.severity == 'blocking',
        )

    def _krafikov_refresh_checks(self):
        """Run the checks on the present values of the bills.

        :return: anomalies that were not there before
        """
        new = self.env['krafikov.bill.agent.anomaly'].sudo()
        for move in self.sudo():
            run = move.krafikov_run_id
            if run:
                new |= new._synchronize(run, self.env['krafikov.bill.agent.rules']._evaluate(move, run.proposal))
                move._krafikov_update_severity()
        return new

    def _krafikov_update_severity(self):
        """Update the highest severity and the flag."""
        for move in self.sudo():
            opened = move.krafikov_run_id.anomaly_ids.filtered(lambda anomaly: anomaly.state == 'open')
            severity = max(opened.mapped('severity'), key=SEVERITY_ORDER.get, default=False)
            flag = move.company_id._krafikov_get_flag(opened.mapped('severity'), abs(move.amount_total_signed))
            if (move.krafikov_severity, move.krafikov_flag) != (severity, flag):
                move._krafikov_write_protected(krafikov_severity=severity, krafikov_flag=flag)

    def _krafikov_revoke_outdated_approval(self):
        for move in self:
            source = move.sudo()
            if (
                source.krafikov_approval_state == 'approved'
                and source.krafikov_approval_fingerprint != source._krafikov_get_fingerprint()
            ):
                move._krafikov_require_approval()
                source.message_post(body=self.env._("The bill was changed after its approval. It must be approved again."))
                move._krafikov_schedule_approval()

    def _krafikov_post_summary(self):
        self.ensure_one()
        move = self.sudo()
        anomalies = move.krafikov_run_id.anomaly_ids.filtered(lambda anomaly: anomaly.state == 'open')
        labels = dict(anomalies._fields['code']._description_selection(self.env))
        body = Markup('<p>%s</p>') % self.env._(
            "The bill agent (%(model)s) read the document. Open anomalies: %(count)s",
            model=move.krafikov_run_id.model_name, count=len(anomalies),
        )
        if anomalies:
            body += Markup('<ul>%s</ul>') % Markup().join(
                Markup('<li><b>%s</b> %s</li>') % (labels[anomaly.code], anomaly.message)
                for anomaly in anomalies.sorted('severity_order', reverse=True)
            )
        move.message_post(body=body)

    # -------------------------------------------------------------------------
    # Approval
    # -------------------------------------------------------------------------

    @api.model
    def _krafikov_user_can_approve(self):
        """Only a real person with the right to approve. Scheduled jobs run as the superuser."""
        return (
            self.env.uid != SUPERUSER_ID
            and self.env.user.has_group('krafikov_account_bill_agent.group_bill_approver')
        )

    def _krafikov_get_uploaders(self):
        move = self.sudo()
        runs = self.env['krafikov.bill.agent.run'].sudo().search([('move_id', '=', move.id)])
        return runs.requested_by_id | move.create_uid.filtered(lambda user: not user._is_superuser())

    def _krafikov_check_separate_approver(self):
        for move in self:
            if move.company_id.krafikov_bill_separate_approver and self.env.user in move._krafikov_get_uploaders():
                raise UserError(self.env._("You uploaded this bill. Another person must approve it."))

    def _krafikov_check_decision(self):
        """Check that the present user may decide about this bill now."""
        self.ensure_one()
        self.check_access('write')
        if not self._krafikov_user_can_approve():
            raise AccessError(self.env._("Only a bill approver can approve or reject a bill."))
        move = self.sudo()
        if not move.krafikov_approval_state or move.state != 'draft':
            raise UserError(self.env._("This bill is not waiting for an approval."))
        if move.krafikov_run_id.state in ('queued', 'running'):
            raise UserError(self.env._("The bill agent has not finished reading the document yet."))

    def action_krafikov_approve(self):
        """Approve the bill exactly as the user sees it.

        The button sends the fingerprint of the values on the screen, so that a change made by
        somebody else in the meantime is not approved unseen.
        """
        self.ensure_one()
        self._krafikov_check_decision()
        self._krafikov_check_separate_approver()
        self.lock_for_update()
        fingerprint = self.sudo()._krafikov_get_fingerprint()
        if self.env.context.get('krafikov_seen_fingerprint') != fingerprint:
            raise UserError(self.env._("The bill has changed since you opened it. Reload the page and check it again."))
        # The world may have changed too, for example through another bill with the same number.
        if self._krafikov_refresh_checks():
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'type': 'warning',
                    'title': self.env._("Not approved yet"),
                    'message': self.env._("A new anomaly was found. Check it, then approve again."),
                    'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
                },
            }
        if blocking := self._krafikov_get_blocking_anomalies():
            raise UserError(self.env._(
                "Blocking anomalies are open:\n%s\n\nCorrect the bill, or accept each of them with a reason.",
                '\n'.join(f'- {anomaly.message}' for anomaly in blocking),
            ))
        self._krafikov_write_protected(
            krafikov_approval_state='approved',
            krafikov_approved_by_id=self.env.uid,
            krafikov_approved_on=fields.Datetime.now(),
            krafikov_approval_fingerprint=fingerprint,
        )
        self.message_post(body=self.env._(
            "Approved: %(vendor)s, %(amount)s",
            vendor=self.partner_id.display_name or '-', amount=self.currency_id.format(self.amount_total),
        ))
        self._krafikov_close_activities()
        return True

    def action_krafikov_reject(self):
        self._krafikov_check_decision()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Reject Bill"),
            'res_model': 'krafikov.bill.agent.reason',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_move_id': self.id},
        }

    def _krafikov_reject(self, reason):
        self._krafikov_check_decision()
        reason = (reason or '').strip()
        if not reason:
            raise UserError(self.env._("Write why the bill is rejected."))
        self._krafikov_require_approval()
        self._krafikov_write_protected(krafikov_approval_state='rejected')
        self.message_post(body=self.env._("Rejected. Reason: %s", reason))
        self._krafikov_close_activities()

    def action_krafikov_request_approval(self):
        """Ask again after a rejection."""
        self.ensure_one()
        self.check_access('write')
        if self.sudo().krafikov_approval_state != 'rejected' or self.state != 'draft':
            raise UserError(self.env._("This bill was not rejected."))
        self._krafikov_require_approval()
        self._krafikov_refresh_checks()
        self.message_post(body=self.env._("Asked for the approval again."))
        self._krafikov_schedule_approval()

    def _krafikov_schedule_approval(self):
        """Give the approver one task per bill."""
        activity_type = 'krafikov_account_bill_agent.mail_activity_type_approve'
        for move in self.sudo():
            if move.state != 'draft' or move.activity_ids.filtered(
                lambda activity: activity.activity_type_id == self.env.ref(activity_type),
            ):
                continue
            excluded = move._krafikov_get_uploaders() if move.company_id.krafikov_bill_separate_approver else None
            approver = move.company_id._krafikov_get_bill_approver(excluded)
            if approver:
                move.activity_schedule(activity_type, user_id=approver.id)

    def _krafikov_close_activities(self):
        self.sudo().activity_unlink(['krafikov_account_bill_agent.mail_activity_type_approve'])
