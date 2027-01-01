from datetime import timedelta
from decimal import Decimal
from statistics import median

from stdnum.eu import vat as eu_vat

from odoo import api, fields, models

from odoo.addons.krafikov_account_bill_agent.lib.matching import (
    normalize_code,
    same_name,
    same_vat,
)

MAX_COMPARED_BILLS = 1000
MIN_HISTORY = 3
USUAL_FACTOR = 3
MAX_AGE_DAYS = 365


class KrafikovBillAgentRules(models.AbstractModel):
    """The checks on a bill. Plain calculations, which never ask an AI.

    A check is a method ``(move, proposal) -> list of findings``. ``proposal`` is what the agent read, or an
    empty dict. Other modules add checks by extending :meth:`_get_checks`.
    """
    _name = 'krafikov.bill.agent.rules'
    _description = "Vendor Bill Checks"

    @api.model
    def _get_checks(self):
        return [
            self._check_duplicate,
            self._check_bank_account,
            self._check_totals,
            self._check_vendor,
            self._check_vat,
            self._check_amount,
            self._check_dates,
        ]

    @api.model
    def _evaluate(self, move, proposal):
        move = move.sudo().with_company(move.company_id)
        return [finding for check in self._get_checks() for finding in check(move, proposal or {})]

    @api.model
    def _finding(self, code, severity, key, message, *evidence):
        """
        :param key: the facts behind the finding, independent of the language
        :param evidence: tuples (label, expected value, found value)
        """
        return {
            'code': code,
            'severity': severity,
            'key': key,
            'message': message,
            'evidence': [
                {'label': label, 'expected': str(expected or ''), 'found': str(found or '')}
                for label, expected, found in evidence
            ],
        }

    def _check_duplicate(self, move, proposal):
        Move = self.env['account.move'].sudo()
        certain = Move
        if reference := normalize_code(move.ref):
            # Odoo compares references letter by letter, so INV-100 and INV 100 are different ones for it.
            certain = Move.search([
                ('commercial_partner_id', '=', move.commercial_partner_id.id),
                ('company_id', '=', move.company_id.id),
                ('move_type', 'in', ('in_refund',) if move.move_type == 'in_refund' else ('in_invoice', 'in_receipt')),
                ('state', '!=', 'cancel'),
                ('ref', '!=', False),
                ('id', '!=', move.id),
            ], order='id desc', limit=MAX_COMPARED_BILLS).filtered(lambda bill: normalize_code(bill.ref) == reference)
        if checksums := move.krafikov_run_id.attachment_id.mapped('checksum'):
            certain |= self.env['krafikov.bill.agent.run'].sudo().search([
                ('company_id', '=', move.company_id.id),
                ('move_id', '!=', move.id),
                ('move_id.state', '!=', 'cancel'),
                ('attachment_id.checksum', 'in', checksums),
            ]).move_id
        # Without both numbers, the same vendor, date and amount must be taken seriously.
        similar = move.duplicated_ref_ids.sudo() - certain
        certain |= similar.filtered(lambda bill: not reference or not bill.ref)
        duplicates = (certain or similar).sorted('id')
        if not duplicates:
            return []
        return [self._finding(
            'DUPLICATE', 'blocking' if certain else 'warning', duplicates.ids,
            self.env._("This bill may have been entered before. Compare it with the bills below.") if certain else
            self.env._("A bill with another number has the same vendor, date and amount."),
            *[(
                self.env._("Similar bill"),
                '',
                ' · '.join(filter(None, [
                    duplicate.name if duplicate.name and duplicate.name != '/' else self.env._("Draft %s", duplicate.id),
                    duplicate.ref,
                    fields.Date.to_string(duplicate.invoice_date) if duplicate.invoice_date else '',
                    duplicate.currency_id.format(duplicate.amount_total),
                ])),
            ) for duplicate in duplicates[:5]],
        )]

    def _get_known_bank_accounts(self, move):
        """Accounts of the vendor that a person trusted or that were used on an earlier posted bill."""
        vendor = move.commercial_partner_id
        accounts = self.env['res.partner.bank'].sudo().with_context(active_test=False).search([
            ('partner_id', 'child_of', vendor.id),
            ('company_id', 'in', [False, *move.company_id.sudo().parent_ids.ids]),
        ])
        used = self.env['account.move'].sudo().search([
            ('commercial_partner_id', '=', vendor.id),
            ('company_id', '=', move.company_id.id),
            ('move_type', 'in', move.get_purchase_types(include_receipts=True)),
            ('state', '=', 'posted'),
            ('partner_bank_id', '!=', False),
            ('id', '!=', move.id),
        ]).partner_bank_id
        return accounts.filtered(lambda account: account.active and (account.allow_out_payment or account in used))

    def _check_bank_account(self, move, proposal):
        printed = normalize_code(proposal.get('vendor_bank_account'))
        selected = normalize_code(move.partner_bank_id.account_number)
        if not move.partner_id or not (printed or selected):
            return []
        known = self._get_known_bank_accounts(move).mapped(lambda account: normalize_code(account.account_number))
        unknown = [number for number in dict.fromkeys([printed, selected]) if number and number not in known]
        if not unknown:
            return []
        evidence = [(self.env._("Bank account"), ', '.join(known), number) for number in unknown]
        if known:
            return [self._finding(
                'BANK_CHANGED', 'blocking', [move.commercial_partner_id.id, unknown],
                self.env._(
                    "The bank account differs from those known for this vendor. This is a common sign of payment "
                    "fraud. Ask the vendor on a phone number you already have, not one from this document.",
                ),
                *evidence,
            )]
        return [self._finding(
            'BANK_CHANGED', 'warning', [move.commercial_partner_id.id, unknown],
            self.env._("No verified bank account is known for this vendor yet. Verify the account before the first payment."),
            *evidence,
        )]

    def _check_totals(self, move, proposal):
        currency = move.currency_id
        evidence = []
        key = []
        printed = {name: proposal.get(name) for name in ('total_untaxed', 'total_tax', 'total')}
        # Each line may be rounded separately.
        rounding = Decimal(str(currency.rounding))
        tolerance = rounding * min(max(len(move.invoice_line_ids), 2), 10)
        if all(printed.values()):
            expected = Decimal(printed['total_untaxed']) + Decimal(printed['total_tax'])
            if abs(expected - Decimal(printed['total'])) > tolerance:
                evidence.append((self.env._("Printed total against printed parts"), expected, printed['total']))
                key.append(['printed', printed])
        for name, label, amount in (
            ('total_untaxed', self.env._("Total without tax"), move.amount_untaxed),
            ('total_tax', self.env._("Tax"), move.amount_tax),
            ('total', self.env._("Total"), move.amount_total),
        ):
            if printed[name] and abs(Decimal(printed[name]) - Decimal(str(currency.round(amount)))) > tolerance:
                evidence.append((label, printed[name], currency.format(amount)))
                key.append([name, printed[name], currency.round(amount)])
        if proposal.get('currency') and proposal['currency'] != currency.name:
            evidence.append((self.env._("Currency"), proposal['currency'], currency.name))
            key.append(['currency', proposal['currency'], currency.name])
        if not evidence:
            return []
        return [self._finding(
            'TOTAL_MISMATCH', 'blocking', key,
            self.env._("The amounts of the bill and those printed on the document do not match."),
            *evidence,
        )]

    def _check_vendor(self, move, proposal):
        vendor = move.commercial_partner_id
        if not vendor:
            return [self._finding(
                'VENDOR_UNKNOWN', 'blocking', [False, proposal.get('vendor_name')],
                self.env._("The vendor is missing. Select the vendor, or create it if it is new."),
                (self.env._("Vendor"), '', proposal.get('vendor_name')),
                (self.env._("VAT number"), '', proposal.get('vendor_vat')),
            )]
        # A vendor that a person selected is the decision of that person.
        if not proposal or proposal.get('applied_partner_id') != move.partner_id.id:
            return []
        accounts = [normalize_code(account.account_number) for account in vendor.bank_ids if account.allow_out_payment]
        if (
            same_vat(vendor.vat, proposal['vendor_vat'])
            or normalize_code(proposal['vendor_bank_account']) in accounts
            or same_name(vendor.name, proposal['vendor_name'])
        ):
            return []
        return [self._finding(
            'VENDOR_UNKNOWN', 'blocking', [vendor.id, proposal['vendor_name'], proposal['vendor_vat']],
            self.env._("Neither the name, the VAT number nor the bank account on the document confirms this vendor."),
            (self.env._("Vendor"), vendor.name, proposal['vendor_name']),
            (self.env._("VAT number"), vendor.vat, proposal['vendor_vat']),
        )]

    def _check_vat(self, move, proposal):
        printed = normalize_code(proposal.get('vendor_vat'))
        vendor = move.commercial_partner_id
        if not printed:
            return []
        if vendor.vat and not same_vat(vendor.vat, printed):
            return [self._finding(
                'VAT_MISMATCH', 'warning', ['differs', vendor.vat, printed],
                self.env._("The VAT number on the document differs from the one of the vendor."),
                (self.env._("VAT number"), vendor.vat, printed),
            )]
        if printed[:2].lower() in eu_vat.MEMBER_STATES and not eu_vat.is_valid(printed):
            return [self._finding(
                'VAT_MISMATCH', 'warning', ['invalid', printed],
                self.env._("The VAT number on the document is not valid."),
                (self.env._("VAT number"), '', printed),
            )]
        return []

    def _check_amount(self, move, proposal):
        if not move.commercial_partner_id or not move.amount_total:
            return []
        amounts = self.env['account.move'].sudo().search([
            ('commercial_partner_id', '=', move.commercial_partner_id.id),
            ('company_id', '=', move.company_id.id),
            ('currency_id', '=', move.currency_id.id),
            ('move_type', '=', move.move_type),
            ('state', '=', 'posted'),
            ('id', '!=', move.id),
        ], order='invoice_date desc, id desc', limit=24).mapped('amount_total')
        usual = median(amounts) if len(amounts) >= MIN_HISTORY else 0
        unusual = usual and not usual / USUAL_FACTOR <= move.amount_total <= usual * USUAL_FACTOR
        # Odoo has its own, statistical check, which needs at least 10 bills.
        if not unusual and not move.abnormal_amount_warning:
            return []
        usual = usual or median(amounts or [0])
        return [self._finding(
            'AMOUNT_UNUSUAL', 'warning', [move.commercial_partner_id.id, move.amount_total],
            self.env._("The amount is far from what this vendor usually charges."),
            (self.env._("Total"), move.currency_id.format(usual), move.currency_id.format(move.amount_total)),
        )]

    def _check_dates(self, move, proposal):
        today = fields.Date.context_today(move)
        invoice_date, due_date = move.invoice_date, move.invoice_date_due
        findings = []
        if invoice_date and invoice_date > today:
            findings.append(self._finding(
                'DATE_SUSPICIOUS', 'warning', ['future', invoice_date],
                self.env._("The date of the bill is in the future."),
                (self.env._("Bill date"), '', invoice_date),
            ))
        if invoice_date and invoice_date < today - timedelta(days=MAX_AGE_DAYS):
            findings.append(self._finding(
                'DATE_SUSPICIOUS', 'warning', ['old', invoice_date],
                self.env._("The bill is more than a year old."),
                (self.env._("Bill date"), '', invoice_date),
            ))
        printed_due = fields.Date.to_date(proposal.get('due_date') or False)
        due_dates = [value for value in (due_date, printed_due) if value and invoice_date and value < invoice_date]
        if due_dates:
            findings.append(self._finding(
                'DATE_SUSPICIOUS', 'warning', ['due', invoice_date, due_dates[0]],
                self.env._("The due date is before the date of the bill."),
                (self.env._("Due date"), self.env._("%s or later", invoice_date), due_dates[0]),
            ))
        return findings
