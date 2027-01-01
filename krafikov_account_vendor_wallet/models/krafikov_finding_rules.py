from odoo import api, fields, models

from odoo.addons.krafikov_account_vendor_wallet.lib.matching import normalize_code

MAX_COMPARED_BILLS = 1000


class KrafikovFindingRules(models.AbstractModel):
    """What the checks of bills and of payouts have in common."""
    _name = 'krafikov.finding.rules'
    _description = "Basis of Checks"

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
        if checksums := (move.import_source_attachment_id | move.message_main_attachment_id).mapped('checksum'):
            same |= Move.search([
                ('company_id', '=', move.company_id.id),
                ('move_type', 'in', move.get_purchase_types(include_receipts=True)),
                ('state', '!=', 'cancel'),
                ('id', '!=', move.id),
                '|', ('import_source_attachment_id.checksum', 'in', checksums),
                ('message_main_attachment_id.checksum', 'in', checksums),
            ])
        return same

    def _describe_bill(self, bill):
        return ' · '.join(filter(None, [
            bill.name if bill.name and bill.name != '/' else self.env._("Draft %s", bill.id),
            bill.ref,
            fields.Date.to_string(bill.invoice_date) if bill.invoice_date else '',
            bill.currency_id.format(bill.amount_total),
        ]))
