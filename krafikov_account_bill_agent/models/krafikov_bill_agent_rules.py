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
from odoo.addons.krafikov_account_bill_agent.lib.wallets import (
    NETWORKS,
    address_key,
    get_format,
    looks_alike,
    parse_network,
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
            self._check_wallets,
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

    def _find_same_documents(self, move):
        """Return the other bills with the same number of the same vendor, or from the same file."""
        Move = self.env['account.move'].sudo()
        same = Move
        if reference := normalize_code(move.ref):
            # Odoo compares references letter by letter, so INV-100 and INV 100 are different ones for it.
            same = Move.search([
                ('commercial_partner_id', '=', move.commercial_partner_id.id),
                ('company_id', '=', move.company_id.id),
                ('move_type', 'in', ('in_refund',) if move.move_type == 'in_refund' else ('in_invoice', 'in_receipt')),
                ('state', '!=', 'cancel'),
                ('ref', '!=', False),
                ('id', '!=', move.id),
            ], order='id desc', limit=MAX_COMPARED_BILLS).filtered(lambda bill: normalize_code(bill.ref) == reference)
        if checksums := move.krafikov_run_id.attachment_id.mapped('checksum'):
            same |= self.env['krafikov.bill.agent.run'].sudo().search([
                ('company_id', '=', move.company_id.id),
                ('move_id', '!=', move.id),
                ('move_id.state', '!=', 'cancel'),
                ('attachment_id.checksum', 'in', checksums),
            ]).move_id
        return same

    def _describe_bill(self, bill):
        return ' · '.join(filter(None, [
            bill.name if bill.name and bill.name != '/' else self.env._("Draft %s", bill.id),
            bill.ref,
            fields.Date.to_string(bill.invoice_date) if bill.invoice_date else '',
            bill.currency_id.format(bill.amount_total),
        ]))

    def _check_duplicate(self, move, proposal):
        reference = normalize_code(move.ref)
        certain = self._find_same_documents(move)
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
            *[(self.env._("Similar bill"), '', self._describe_bill(duplicate)) for duplicate in duplicates[:5]],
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

    def _check_wallets(self, move, proposal):
        """Compare the wallets on the document with those that a person verified.

        Transfers of stablecoins cannot be taken back, so this is stricter than the check of bank accounts: a
        vendor who was paid by bank until now and suddenly asks for a wallet is a blocking anomaly too.
        """
        vendor = move.commercial_partner_id
        if not vendor:
            return []
        wallets = self.env['krafikov.partner.wallet'].sudo()
        known = wallets.search([('partner_id', '=', vendor.id), ('verified', '=', True)])
        findings = []
        for printed in proposal.get('vendor_wallets') or []:
            key = address_key(printed['address'])
            network = parse_network(printed['network'])
            evidence = (self.env._("Wallet"), self._describe_wallets(known), ' '.join(filter(None, [
                printed['address'], printed['token'], printed['network'],
                printed['memo'] and self.env._("memo %s", printed['memo']),
            ])))
            address_format = get_format(printed['address'])
            if not address_format or (network and NETWORKS[network][1] != address_format):
                findings.append(self._finding(
                    'WALLET_INVALID', 'warning', [key, network],
                    self.env._(
                        "This is not a valid address of a supported network. It may be misprinted, misread or altered.",
                    ),
                    evidence,
                ))
            same = known.filtered(lambda wallet, key=key: wallet.address_key == key)
            if same.filtered(lambda wallet, network=network, memo=printed['memo']: (
                (not network or wallet.network == network) and (wallet.memo or '') == memo
            )):
                continue
            others = wallets.search([('address_key', '=', key), ('partner_id', '!=', vendor.id)]).partner_id
            facts = [vendor.id, key, network, printed['memo']]
            if others:
                facts.append(others.ids)
                evidence = (evidence, (self.env._("Saved for another vendor"), '', ', '.join(others.mapped('name'))))
            else:
                evidence = (evidence,)
            if same:
                message = self.env._("The address is known, but for another network or memo. The money could be lost.")
            elif any(looks_alike(key, wallet.address_key) for wallet in known):
                message = self.env._(
                    "The address begins and ends like a known one, but it is a different one. This is a typical fraud. "
                    "Do not pay, and ask the vendor on a phone number you already have.",
                )
            elif known:
                message = self.env._(
                    "The wallet differs from those saved for this vendor. Transfers of stablecoins cannot be taken "
                    "back. Ask the vendor on a phone number you already have, not one from this document.",
                )
            elif others:
                message = self.env._("This wallet belongs to another vendor.")
            elif self._get_known_bank_accounts(move):
                message = self.env._(
                    "This vendor was paid by bank until now and asks for a wallet. This is a common sign of payment "
                    "fraud. Ask the vendor on a phone number you already have, not one from this document.",
                )
            else:
                findings.append(self._finding(
                    'WALLET_CHANGED', 'warning', facts,
                    self.env._("No verified wallet is known for this vendor yet. Verify it before the first payment."),
                    *evidence,
                ))
                continue
            findings.append(self._finding('WALLET_CHANGED', 'blocking', facts, message, *evidence))
        return findings

    def _describe_wallets(self, wallets):
        return ', '.join(f'{wallet.address} ({wallet._get_network_label()})' for wallet in wallets)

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
