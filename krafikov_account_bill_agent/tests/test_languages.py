import json

from odoo import Command
from odoo.tests import tagged
from odoo.tools import file_open, file_path

from .common import BillAgentCommon

LANGUAGES = ('en', 'pt', 'ru', 'ar', 'am', 'zh', 'my', 'ta', 'vi')


@tagged('post_install', '-at_install')
class TestLanguages(BillAgentCommon):
    """The way of a document through the module, in every language. What a real model reads is not tested here."""

    def _read_sample(self, language, suffix='pdf', mimetype='application/pdf'):
        folder = 'krafikov_account_bill_agent/tests/invoices'
        with file_open(f'{folder}/{language}.json') as file:
            expected = json.load(file)['expected']
        with open(file_path(f'{folder}/{language}.{suffix}'), 'rb') as file:
            content = file.read()
        currency = self.env['res.currency'].with_context(active_test=False).search([('name', '=', expected['currency'])])
        currency.active = True
        vendor = self.env['res.partner'].create({
            # Stored as a person would, without the legal form in capitals or the like.
            'name': expected['vendor_name'],
            'supplier_rank': 1,
            'bank_ids': [Command.create({'account_number': expected['vendor_bank_account'], 'allow_out_payment': True})],
        })
        tax = self.env['account.tax'].create({
            'name': f"Tax {language}", 'amount': float(expected['tax_rate']), 'type_tax_use': 'purchase',
        })
        digits = {'ar': 0x660, 'my': 0x1040}.get(language)

        def local(value):
            """Write digits as a careless model would copy them."""
            return ''.join(chr(digits + int(c)) if digits and c in '0123456789' else c for c in value)

        proposal = self.proposal(
            vendor_id=vendor.id,
            lines=[self.line(**line, tax_ids=tax.ids) for line in expected['lines']],
            **{name: local(expected[name]) for name in (
                'vendor_vat', 'vendor_bank_account', 'invoice_number', 'total_untaxed', 'total_tax', 'total',
                'invoice_date', 'due_date',
            )},
            vendor_name=expected['vendor_name'], currency=expected['currency'], payment_reference='',
        )
        steps = self.steps(proposal)
        # Found by the name alone.
        steps[0] = self.call('search_vendor', name=expected['vendor_name'], vat='', bank_account='')
        if calendar := expected.get('calendar'):
            for date in (calendar[1:4], calendar[4:]):
                steps.insert(1, self.call(
                    'convert_date', calendar=calendar[0], **dict(zip(('year', 'month', 'day'), date, strict=True)),
                ))
        self.script(steps)
        bill = self.upload(content, f'{language}.{suffix}', mimetype)
        self.process()
        return bill, expected, vendor

    def test_all_languages(self):
        for language in LANGUAGES:
            with self.subTest(language):
                bill, expected, vendor = self._read_sample(language)
                self.assertEqual(bill.krafikov_check_state, 'done', bill.sudo().krafikov_check_id.note)
                self.assertRecordValues(bill, [{
                    'partner_id': vendor.id, 'ref': expected['invoice_number'],
                    'partner_bank_id': vendor.bank_ids.id,
                }])
                self.assertEqual(bill.currency_id.name, expected['currency'])
                self.assertEqual(str(bill.invoice_date), expected['invoice_date'])
                self.assertAlmostEqual(bill.amount_total, float(expected['total']), 2)
                self.assertEqual(
                    bill.invoice_line_ids.mapped('name'), [line['description'] for line in expected['lines']],
                )
                codes = set(self.codes(bill))
                # These samples have fixed dates.
                self.assertFalse(codes - {'DATE_SUSPICIOUS', 'LOW_CONFIDENCE'})
                self.assertEqual('LOW_CONFIDENCE' in codes, language == 'am')

    def test_images(self):
        for language in ('ar', 'zh'):
            bill, expected, _vendor = self._read_sample(language, 'png', 'image/png')
            self.assertEqual(bill.ref, expected['invoice_number'])

    def test_duplicate_in_other_digits(self):
        self.posted_bill(ref='2026-0731', invoice_date=self.today)
        bill = self.read_bill(invoice_number='٢٠٢٦-٠٧٣١', invoice_date=str(self.today))
        self.assertEqual(self.codes(bill), ['DUPLICATE'])

    def test_transliterated_vendor_needs_a_person(self):
        self.vendor.write({'name': "Severny Veter", 'vat': False})
        steps = self.steps(vendor_name="ООО «Северный Ветер»", vendor_vat='', vendor_bank_account='')
        steps[0] = self.call('search_vendor', name="Severny Veter", vat='', bank_account='')
        self.assertEqual(self.codes(self.read_bill(steps)), ['VENDOR_UNKNOWN'])
