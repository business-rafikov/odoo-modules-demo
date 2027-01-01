import json
import logging
import time
from dataclasses import replace
from datetime import timedelta

from odoo import Command, api, fields, models, modules
from odoo.exceptions import AccessError, LockError, UserError, ValidationError
from odoo.fields import Domain

from odoo.addons.krafikov_account_bill_agent.lib.prompt import (
    CONFIRM_SYSTEM_PROMPT,
    CONFIRM_USER_PROMPT,
    SYSTEM_PROMPT,
    USER_PROMPT,
)
from odoo.addons.krafikov_account_bill_agent.lib.proposal import (
    SUBMIT_SCHEMA,
    ProposalError,
    clean_proposal,
)
from odoo.addons.krafikov_account_bill_agent.lib.verification import (
    CONFIRM_SCHEMA,
    CONFIRMED_FIELDS,
    correct_separators,
    find_unconfirmed,
    get_small_size,
    is_same,
)
from odoo.addons.krafikov_ai_model_connector.providers import (
    AgentReport,
    AIBudgetError,
    AIConfigurationError,
    AIError,
    AITemporaryError,
    Document,
    Message,
    Tool,
    has_right_to_left_text,
    read_pdf_text,
    render_pages,
)
from odoo.addons.krafikov_common.lib.calendars import (
    CALENDARS,
    to_gregorian,
)
from odoo.addons.krafikov_common.lib.matching import (
    normalize_code,
    normalize_name,
    same_name,
    same_vat,
    to_ascii_digits,
)

_logger = logging.getLogger(__name__)

# A job takes further bills only within this time, because the server limits the time of a job.
SECONDS_PER_JOB = 10
MAX_RESULTS = 30
# The important values stand on the first pages or on the last one.
FIRST_PAGES_TO_CONFIRM = 2
# Vendors whose names are compared one by one, which finds other spellings that a database search misses.
MAX_COMPARED_VENDORS = 5000
EXPENSE_ACCOUNT_TYPES = (
    'expense', 'expense_direct_cost', 'expense_depreciation', 'asset_fixed', 'asset_prepayments',
)


class LookupSession:
    """The records that the lookups of one run returned. The proposal may only refer to these."""

    def __init__(self):
        self.vendors = set()
        self.taxes = set()
        self.accounts = set()
        self.converted_dates = {}
        self.proposal = None


class KrafikovBillCheck(models.Model):
    """The agent reads the document before the checks run."""
    _inherit = 'krafikov.bill.check'

    kind = fields.Selection(selection_add=[('ai', "Read by AI")], ondelete={'ai': 'set default'})
    user_id = fields.Many2one('res.users', string="Responsible", help="The agent sees only what this user may see.")
    connection_id = fields.Many2one('krafikov.ai.connection', groups='base.group_system', ondelete='set null')
    model_name = fields.Char(string="AI Model")
    tool_log = fields.Json()
    tool_log_text = fields.Text(string="Steps", compute='_compute_tool_log_text')
    turns = fields.Integer(string="Answers")
    input_tokens = fields.Integer()
    output_tokens = fields.Integer()
    attempts = fields.Integer()
    next_attempt = fields.Datetime()
    waiting_for_budget = fields.Boolean()
    started_on = fields.Datetime()

    @api.depends('tool_log')
    def _compute_tool_log_text(self):
        for run in self:
            run.tool_log_text = json.dumps(run.tool_log, indent=2, ensure_ascii=False) if run.tool_log else False

    # -------------------------------------------------------------------------
    # Queue
    # -------------------------------------------------------------------------

    @api.model
    def _trigger_worker(self, at=None):
        self.env.ref('krafikov_account_bill_agent.ir_cron_process_runs').sudo()._trigger(at)

    @api.model
    def _commit(self):
        """End the transaction, so that no lock and no old snapshot is kept while the AI answers."""
        # While modules are installed, the demo data must not commit half an installation.
        if not modules.module.current_test and self.pool.ready:
            self.env.cr.commit()

    @api.model
    def _cron_read_documents(self):
        """Read the waiting documents, oldest first."""
        self._recover_interrupted()
        end = time.monotonic() + SECONDS_PER_JOB
        domain = Domain('state', '=', 'queued') & (
            Domain('next_attempt', '=', False) | Domain('next_attempt', '<=', fields.Datetime.now())
        )
        for run in self.search(domain, order='id'):
            if time.monotonic() > end:
                # A new job has the full time of the server again.
                self._trigger_worker()
                break
            # Another worker or a user may have changed the run since the search.
            run = run.try_lock_for_update().filtered_domain(domain)
            if run:
                run._process()
                self._commit()

    @api.model
    def _recover_interrupted(self):
        """Put runs back into the queue whose worker was stopped, for example by a server restart."""
        now = fields.Datetime.now()
        for run in self.search([('state', '=', 'running')]):
            limits = run.company_id._krafikov_get_ai_limits()
            if run.started_on and run.started_on > now - timedelta(seconds=max(900, 3 * limits.time_limit)):
                continue
            run = run.try_lock_for_update()
            if not run:
                continue
            if run.attempts < limits.max_attempts:
                run.state = 'queued'
            else:
                run._fail(self.env._("The server stopped the agent several times before it was finished."))

    def _process(self):
        """Read one document, fill in the bill and check it. Problems end up in the state of the run."""
        self.ensure_one()
        company = self.company_id.sudo()
        limits = company._krafikov_get_ai_limits()
        # An answer that was already paid is applied in any case.
        if not self.proposal:
            try:
                company._krafikov_check_ai_budget()
            except AIBudgetError as error:
                self._wait_for_budget(error)
                return
        self.write({
            'state': 'running',
            'waiting_for_budget': False,
            'started_on': fields.Datetime.now(),
            'next_attempt': False,
            'user_id': self._get_responsible_user().id,
            'connection_id': (self.connection_id or company.krafikov_ai_connection_id).id,
        })
        # After the AI has answered, a delay in applying the answer must not cause a second paid call.
        if not self.proposal:
            self.attempts += 1
            self._commit()
            report = AgentReport()
            try:
                proposal = self._ask_agent(limits, report)
            except AIBudgetError as error:
                # Another task used the rest of the budget in the meantime. This was no attempt.
                self.attempts -= 1
                self._wait_for_budget(error)
                return
            except AITemporaryError as error:
                self._store_report(report)
                if self.attempts < limits.max_attempts:
                    self._retry(limits.retry_delay * 2 ** (self.attempts - 1), str(error))
                else:
                    self._fail(str(error))
                return
            except AIError as error:
                self._store_report(report)
                self._fail(str(error))
                return
            except (AccessError, UserError) as error:
                self._store_report(report)
                self._fail(str(error))
                return
            except Exception:
                _logger.exception("Bill agent run %s failed", self.id)
                if not modules.module.current_test and self.pool.ready:
                    self.env.cr.rollback()
                    # The rollback has also removed the record of the connector.
                    self.sudo().connection_id._record_usage(company, report.input_tokens, report.output_tokens)
                self._store_report(report)
                self._fail(self.env._("An unexpected error occurred. Details are in the server log."))
                return
            self._store_report(report)
            self.proposal = proposal
            self._commit()
        try:
            self.move_id.lock_for_update()
        except LockError:
            self._retry(1, self.env._("The bill was being edited."))
            return
        self._finish()

    def _store_report(self, report):
        self.write({
            'turns': self.turns + report.turns,
            'input_tokens': self.input_tokens + report.input_tokens,
            'output_tokens': self.output_tokens + report.output_tokens,
            'tool_log': (self.tool_log or []) + report.calls,
        })

    def _retry(self, minutes, note):
        at = fields.Datetime.now() + timedelta(minutes=minutes)
        self.write({'state': 'queued', 'next_attempt': at, 'note': note})
        self._trigger_worker(at)

    def _wait_for_budget(self, error):
        """Let all documents of the company that the AI has not read yet wait for the next period."""
        self.ensure_one()
        others = self.search([
            ('state', '=', 'queued'), ('company_id', '=', self.company_id.id), ('id', '!=', self.id),
        ]).filtered(lambda run: not run.proposal)
        runs = self | others.try_lock_for_update()
        runs.write({
            'state': 'queued',
            'next_attempt': error.retry_at,
            'waiting_for_budget': True,
            'note': str(error),
        })
        self._trigger_worker(error.retry_at)
        self.company_id._krafikov_notify_ai_budget(error)

    @api.model
    def _wake_up_waiting_for_budget(self, companies):
        runs = self.search([
            ('waiting_for_budget', '=', True), ('state', '=', 'queued'), ('company_id', 'in', companies.ids),
        ])
        if runs:
            runs.write({'next_attempt': False, 'waiting_for_budget': False, 'note': False})
            self._trigger_worker()

    def _fail(self, note):
        """Leave the bill as a normal draft, which a person can fill in."""
        self.write({'state': 'failed', 'note': note, 'finished_on': fields.Datetime.now()})
        self.move_id._krafikov_refresh_checks()
        self.move_id.message_post(body=self.env._(
            "The bill agent could not read the document: %s Fill in the bill by hand, or read it again with "
            "\"Reload Data\".", note,
        ))
        self.move_id._krafikov_schedule_approval()

    def _get_responsible_user(self):
        """Return the user whose access rights limit what the agent can see."""
        self.ensure_one()
        company = self.company_id
        candidate = self.requested_by_id
        if (
            candidate and candidate.active and company in candidate.company_ids
            and candidate.has_group('account.group_account_invoice')
        ):
            return candidate
        group = self.env.ref('account.group_account_invoice').sudo()
        return company._krafikov_get_bill_approver() or group.all_user_ids.filtered(
            lambda user: user.active and not user._is_superuser() and company in user.company_ids,
        ).sorted('id')[:1]

    # -------------------------------------------------------------------------
    # Agent
    # -------------------------------------------------------------------------

    def _get_user_env(self):
        """Environment of the responsible user, limited to the company of the bill."""
        if not self.user_id:
            raise UserError(self.env._("No user with invoicing rights exists in this company."))
        return self.with_user(self.user_id).with_context(
            allowed_company_ids=self.company_id.ids, lang=self.user_id.lang,
        ).env

    def _ask_agent(self, limits, report):
        connection = self.sudo().connection_id
        if not connection:
            raise AIConfigurationError(self.env._("No AI connection is selected in the settings of the AI connector."))
        self.model_name = connection.model or connection.name
        attachment = self.attachment_id
        if not attachment.exists():
            raise UserError(self.env._("The document was deleted."))
        env = self._get_user_env()
        company = self.company_id
        system = SYSTEM_PROMPT.format(
            company=company.name,
            vat=company.vat or '-',
            country=company.country_id.name or '-',
            currency=company.currency_id.name,
            today=fields.Date.context_today(self),
            language=env['res.lang']._get_data(code=env.lang or 'en_US').name or 'English',
        )
        session = LookupSession()
        tools = self._get_tools()
        document = Document(attachment.name, attachment.mimetype, attachment.raw.content)
        message = Message(role='user', text=USER_PROMPT, documents=[document])
        deadline = time.monotonic() + limits.time_limit
        agent = self.with_env(env)

        def call_tool(name, arguments):
            _tool, handler = tools[name]
            try:
                # A failing query must not make the rest of the transaction unusable.
                with env.cr.savepoint():
                    result = getattr(agent, handler)(session, arguments)
            except (AccessError, UserError, ProposalError, ValueError, TypeError, KeyError) as error:
                return f"Error: {error}", True, False
            return json.dumps(result, ensure_ascii=False, default=str), False, session.proposal is not None

        connection._run_agent(
            system, message, [tool for tool, _handler in tools.values()], call_tool, limits, report,
            company=company,
        )
        proposal = session.proposal
        if proposal['document_type'] != 'other':
            self._confirm_proposal(connection, document, proposal, limits, report, deadline)
        return proposal

    def _confirm_proposal(self, connection, document, proposal, limits, report, deadline):
        """Correct wrong separators, and name the important values that a second look does not confirm."""
        def doubt(field, reason):
            proposal['uncertain_fields'].append({'field': field, 'reason': reason})

        if correct_separators(proposal):
            doubt('total', self.env._("The dots in the totals were taken as thousands separators, because the lines prove it."))
        is_pdf = document.mimetype == 'application/pdf'
        if not is_pdf and (size := get_small_size(document.content)):
            doubt('document', self.env._(
                "The image is small (%(width)s × %(height)s pixels), so small print can be misread. Ask for the PDF or a larger image.",
                width=size[0], height=size[1],
            ))
        if not self.company_id.krafikov_read_twice:
            return
        text = read_pdf_text(document.content) if is_pdf else ''
        names = find_unconfirmed(proposal, '' if has_right_to_left_text(text) else text)
        if not names:
            return
        try:
            second = self._read_again(connection, document, limits, report, deadline)
        except AIError as error:
            # The first answer is complete and paid for.
            _logger.info("Bill agent run %s: the second reading failed: %s", self.id, error)
            second = None
        for name in names:
            if second is None:
                doubt(name, self.env._("The value could not be confirmed by a second reading. Compare it with the document."))
            elif not is_same(name, proposal[name], second[name]):
                doubt(name, self.env._(
                    "Two readings differ: %(first)s and %(second)s. Compare with the document.",
                    first=proposal[name], second=second[name] or '-',
                ))

    def _read_again(self, connection, document, limits, report, deadline):
        """Ask the model once more for the important values, without telling it the first answer.

        :raise AIError: if there is no usable answer
        """
        # Another name, so that a script can tell the two readings apart.
        documents = [replace(document, name=f'{document.name}, second reading')]
        if document.mimetype == 'application/pdf' and connection.supports_images:
            # Another view than the first time, which does not depend on the text in the PDF.
            pages = render_pages(document.content)
            documents = [
                Document(f'{document.name}, page {number}', 'image/jpeg', page)
                for number, page in enumerate(pages, start=1)
                if number <= FIRST_PAGES_TO_CONFIRM or number == len(pages)
            ]
        values = {}

        def call_tool(name, arguments):
            if set(arguments) != set(CONFIRMED_FIELDS) or not all(isinstance(value, str) for value in arguments.values()):
                return "All three values must be strings.", True, False
            values.update({name: value[:200] for name, value in arguments.items()})
            return 'ok', False, True

        second = AgentReport()
        try:
            connection._run_agent(
                CONFIRM_SYSTEM_PROMPT, Message(role='user', text=CONFIRM_USER_PROMPT, documents=documents),
                [Tool('report_values', "Hand in the three values. This ends the task.", CONFIRM_SCHEMA)], call_tool,
                replace(
                    limits, max_turns=min(limits.max_turns, 3), time_limit=deadline - time.monotonic(),
                    max_tokens=limits.max_tokens - report.input_tokens - report.output_tokens,
                ),
                second, company=self.company_id,
            )
        finally:
            report.turns += second.turns
            report.input_tokens += second.input_tokens
            report.output_tokens += second.output_tokens
            report.calls += second.calls
        return values

    @api.model
    def _get_tools(self):
        """Return the tools of the agent: name -> (tool, name of the method that runs it).

        All of them only read. Other modules can add their own.
        """
        def schema(**properties):
            return {
                'type': 'object',
                'properties': properties,
                'required': list(properties),
                'additionalProperties': False,
            }

        def text(description):
            return {'type': 'string', 'description': description}

        vendor_id = {'type': 'integer', 'description': "ID from search_vendor."}
        tools = {
            '_tool_search_vendor': Tool(
                'search_vendor',
                "Find the supplier among the known vendors. Use an empty string for unknown values. Each result says "
                "which of the values match.",
                schema(name=text("Name as printed"), vat=text("VAT number"), bank_account=text("IBAN or account number")),
            ),
            '_tool_get_vendor_history': Tool(
                'get_vendor_history',
                "Show the latest bills of a vendor with the accounts and taxes that were used.",
                schema(vendor_id=vendor_id),
            ),
            '_tool_search_taxes': Tool(
                'search_taxes',
                "List the purchase taxes of the company.",
                schema(rate=text("Only taxes with this percentage, for example 21. Empty for all.")),
            ),
            '_tool_search_accounts': Tool(
                'search_accounts',
                "Find expense and asset accounts by words of their name or by the start of their code.",
                schema(query=text("Words or code. Empty for all.")),
            ),
            '_tool_convert_date': Tool(
                'convert_date',
                "Convert a date of another calendar to the Gregorian calendar.",
                schema(
                    calendar={'type': 'string', 'enum': list(CALENDARS)},
                    year={'type': 'integer'},
                    month={'type': 'integer', 'description': "Number of the month, 1 to 12, or 13 for Pagume."},
                    day={'type': 'integer'},
                ),
            ),
            '_tool_submit_bill': Tool('submit_bill', "Hand in the result. This ends the task.", SUBMIT_SCHEMA),
        }
        return {tool.name: (tool, handler) for handler, tool in tools.items()}

    def _tool_search_vendor(self, session, arguments):
        name, vat, account = (str(arguments.get(key) or '').strip() for key in ('name', 'vat', 'bank_account'))
        Partner = self.env['res.partner']
        company_domain = Domain(Partner._check_company_domain(self.company_id))
        own = self.company_id.partner_id
        matches = {}

        def add(partners, reason):
            for partner in partners.commercial_partner_id - own:
                matches.setdefault(partner, set()).add(reason)

        if code := normalize_code(vat):
            # Stored numbers may contain separators, so the database only compares the end of the number.
            candidates = Partner.search(company_domain & Domain.OR(
                Domain('vat', '=ilike', f'%{code[-2:-1]}{separator}{code[-1]}') for separator in ('', ' ', '.', '-', '/')
            ))
            add(candidates.filtered(lambda partner: same_vat(partner.vat, vat)), 'vat')
        if account := normalize_code(account):
            add(self.env['res.partner.bank'].search([('sanitized_account_number', '=', account)]).partner_id, 'bank account')
        if normalize_name(name):
            suppliers = Partner.search_fetch(
                company_domain & Domain('name', '!=', False), ['name'],
                order='supplier_rank desc, id desc', limit=MAX_COMPARED_VENDORS,
            )
            add(suppliers.filtered(lambda partner: same_name(partner.name, name)), 'name')
            add(Partner.search(company_domain & Domain('name', 'ilike', name), limit=10), 'part of the name')
        partners = sorted(matches, key=lambda partner: (-len(matches[partner]), -partner.supplier_rank, partner.id))[:10]
        session.vendors.update(partner.id for partner in partners)
        return [{
            'id': partner.id,
            'name': partner.name,
            'vat': partner.vat or '',
            'city': partner.city or '',
            'country': partner.country_id.code or '',
            'matches': sorted(matches[partner]),
        } for partner in partners]

    def _tool_get_vendor_history(self, session, arguments):
        vendor_id = arguments.get('vendor_id')
        if vendor_id not in session.vendors:
            raise UserError(self.env._("Use an ID from search_vendor."))
        bills = self.env['account.move'].search([
            ('commercial_partner_id', '=', vendor_id),
            ('company_id', '=', self.company_id.id),
            ('move_type', 'in', ('in_invoice', 'in_refund')),
            ('state', '=', 'posted'),
        ], order='invoice_date desc, id desc', limit=5)
        result = []
        for bill in bills:
            lines = bill.invoice_line_ids.filtered(lambda line: line.display_type == 'product')[:15]
            session.taxes.update(lines.tax_ids.filtered('active').ids)
            session.accounts.update(lines.account_id.filtered('active').ids)
            result.append({
                'number': bill.ref or '',
                'date': bill.invoice_date,
                'total': bill.amount_total,
                'currency': bill.currency_id.name,
                'lines': [{
                    'description': line.name or '',
                    'amount': line.price_subtotal,
                    'account': {'id': line.account_id.id, 'name': line.account_id.name},
                    'taxes': [{'id': tax.id, 'name': tax.name, 'rate': tax.amount} for tax in line.tax_ids],
                } for line in lines],
            })
        return result

    def _tool_search_taxes(self, session, arguments):
        domain = Domain(self.env['account.tax']._check_company_domain(self.company_id))
        domain &= Domain('type_tax_use', '=', 'purchase')
        if rate := to_ascii_digits(str(arguments.get('rate') or '')).strip().rstrip('%'):
            domain &= Domain('amount', '=', float(rate)) & Domain('amount_type', '=', 'percent')
        taxes = self.env['account.tax'].search(domain, limit=MAX_RESULTS)
        session.taxes.update(taxes.ids)
        return [{
            'id': tax.id,
            'name': tax.name,
            'rate': tax.amount if tax.amount_type == 'percent' else '',
            'kind': tax.amount_type,
            'description': tax.invoice_label or '',
        } for tax in taxes]

    def _tool_search_accounts(self, session, arguments):
        domain = Domain(self.env['account.account']._check_company_domain(self.company_id))
        domain &= Domain('account_type', 'in', EXPENSE_ACCOUNT_TYPES)
        if words := str(arguments.get('query') or '').split()[:5]:
            domain &= Domain.OR(
                condition for word in words for condition in (
                    Domain('name', 'ilike', word), Domain('code', '=like', f'{word}%'),
                )
            )
        accounts = self.env['account.account'].search(domain, limit=MAX_RESULTS)
        session.accounts.update(accounts.ids)
        return [{'id': account.id, 'code': account.code, 'name': account.name} for account in accounts]

    def _tool_convert_date(self, session, arguments):
        calendar = arguments.get('calendar')
        year, month, day = (arguments.get(name) for name in ('year', 'month', 'day'))
        result = to_gregorian(calendar, year, month, day).isoformat()
        session.converted_dates[result] = f'{day}.{month}.{year} ({calendar})'
        return result

    def _tool_submit_bill(self, session, arguments):
        proposal = clean_proposal(arguments, session.vendors, session.taxes, session.accounts)
        proposal['converted_dates'] = {
            name: session.converted_dates[proposal[name]]
            for name in ('invoice_date', 'due_date') if proposal[name] in session.converted_dates
        }
        session.proposal = proposal
        return 'ok'

    # -------------------------------------------------------------------------
    # Result
    # -------------------------------------------------------------------------

    def _finish(self):
        """Fill in the bill from the proposal, run the checks and ask for the approval."""
        move = self.move_id
        proposal = dict(self.proposal)
        if proposal['document_type'] == 'other':
            self._fail(self.env._("The document is not an invoice or a credit note."))
            return
        note = False
        if move.state != 'draft' or move.invoice_line_ids:
            note = self.env._("The bill was filled in by a person in the meantime. Their values were kept.")
        else:
            try:
                with self.env.cr.savepoint():
                    partner = self._apply(move, proposal)
            except (AccessError, UserError, ValidationError) as error:
                self._fail(self.env._("The result could not be written to the bill: %s", error))
                return
            proposal['applied_partner_id'] = partner.id
            self.proposal = proposal
        self.write({'state': 'done', 'note': note, 'finished_on': fields.Datetime.now()})
        for finding in self._get_ai_findings(proposal):
            self.env['krafikov.bill.anomaly']._create_finding(self, finding, source='ai')
        move._krafikov_refresh_checks()
        move._krafikov_post_summary()
        move._krafikov_schedule_approval()

    def _apply(self, move, proposal):
        """Write the proposal to the empty draft, with the rights of the responsible user.

        :return: the vendor that was set by the agent, if any
        """
        env = self._get_user_env()
        move = env['account.move'].browse(move.id).with_context(
            krafikov_skip_refresh=True, skip_is_manually_modified=True,
        )
        currency = env['res.currency'].with_context(active_test=False).search([('name', '=', proposal['currency'])])
        vendor = env['res.partner'].browse(proposal['vendor_id'])
        if proposal['document_type'] == 'credit_note' and move.move_type == 'in_invoice':
            move.action_switch_move_type()
        with move._get_edi_creation() as bill:
            bill.document_tax_mode = 'tax_excluded'
            if vendor:
                bill.partner_id = vendor
            bill.ref = proposal['invoice_number']
            bill.invoice_date = proposal['invoice_date'] or False
            if proposal['due_date']:
                bill.invoice_payment_term_id = False
                bill.invoice_date_due = proposal['due_date']
            if currency:
                bill.currency_id = currency
            bill.payment_reference = proposal['payment_reference']
            bill.invoice_origin = proposal['purchase_order_reference']
            account = bill.partner_id.commercial_partner_id.bank_ids.filtered(
                lambda bank: bank.sanitized_account_number == normalize_code(proposal['vendor_bank_account']),
            )[:1]
            if account:
                bill.partner_bank_id = account
            bill.invoice_line_ids = [Command.create({
                'name': line['description'],
                'quantity': float(line['quantity']),
                'price_unit': float(line['unit_price']),
                'discount': float(line['discount_percent']),
                'tax_ids': [Command.set(line['tax_ids'])],
                **({'account_id': line['account_id']} if line['account_id'] else {}),
            }) for line in proposal['lines']]
        return vendor

    def _get_ai_findings(self, proposal):
        """Turn what the agent was unsure about, and what it noticed, into anomalies."""
        findings = []

        def uncertain(field, reason):
            findings.append({
                'code': 'LOW_CONFIDENCE',
                'severity': 'warning',
                'message': reason,
                'evidence': [{'label': self.env._("Field"), 'expected': '', 'found': field}],
            })

        for entry in proposal['uncertain_fields']:
            uncertain(entry['field'], entry['reason'] or self.env._("The AI is not sure about this field."))
        for field, printed in proposal.get('converted_dates', {}).items():
            uncertain(field, self.env._("The date was converted from another calendar: %s", printed))
        if not proposal['total']:
            uncertain('total', self.env._("No total was found on the document, so the amounts could not be compared."))
        if not proposal['invoice_number']:
            uncertain('invoice_number', self.env._("No document number was found, so duplicates are harder to detect."))
        findings += [{'code': 'AI_OBSERVATION', 'severity': 'info', 'message': note} for note in proposal['observations'] if note]
        return findings
