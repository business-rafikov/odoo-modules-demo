import io
import json

from PIL import Image

from odoo.tests import BaseCase, tagged
from odoo.tools import file_open, file_path

from odoo.addons.krafikov_account_bill_agent.demo.sample_invoices import make_invoice_pdf
from odoo.addons.krafikov_account_bill_agent.lib.verification import (
    correct_separators,
    find_unconfirmed,
    is_in_text,
    is_same,
)
from odoo.addons.krafikov_account_bill_check.tests.common import IBAN
from odoo.addons.krafikov_ai_model_connector.providers import (
    has_right_to_left_text,
    read_pdf_text,
)

from .common import BillAgentCommon
from .test_languages import LANGUAGES


@tagged('post_install', '-at_install')
class TestVerificationRules(BaseCase):

    def test_samples(self):
        """What is printed on the samples is found in the text of each PDF, except the Arabic one."""
        for language in LANGUAGES:
            with self.subTest(language):
                folder = 'krafikov_account_bill_agent/tests/invoices'
                with file_open(f'{folder}/{language}.json') as file:
                    expected = json.load(file)['expected']
                with open(file_path(f'{folder}/{language}.pdf'), 'rb') as file:
                    text = read_pdf_text(file.read())
                self.assertEqual(has_right_to_left_text(text), language == 'ar')
                if language != 'ar':
                    self.assertEqual(find_unconfirmed(expected, text), [])

    def test_codes_in_a_text(self):
        for value, text, found in (
            ('26312000000123456789', "发票号码: 26312000000123456789\n", True),
            ('2631200000123456789', "发票号码: 26312000000123456789\n", False),
            ('6312000000123456789', "发票号码: 26312000000123456789\n", False),
            ('NP-2026', "Number NP-2026-118", False),
            ('2026-118', "Number NP-2026-118", False),
            ('NP 2026/118', "Number np-2026-118.", True),
            ('0088421', "အမှတ်: ၀၀၈၈၄၂၁", True),
            (IBAN, "IBAN NL91 ABNA 0417 1643 00", True),
        ):
            self.assertEqual(is_in_text('invoice_number', value, text), found, (value, text))

    def test_totals_in_a_text(self):
        for value, text, found in (
            ('2546.10', "Total 2.546,10 €", True), ('58380.60', "58 380,60 руб.", True),
            ('136290.00', "1,36,290.00", True), ('6996000', "6.996.000 ₫", True), ('363', "363", True),
            ('6996.000', "6.996.000 ₫", False), ('374.40', "1,374.40", False), ('45937.50', "461,475.00", False),
        ):
            self.assertEqual(is_in_text('total', value, text), found, (value, text))

    def test_same(self):
        self.assertTrue(is_same('invoice_number', 'FT 2026/482', 'FT2026/482'))
        self.assertFalse(is_same('invoice_number', '2026-0731', '0731-2026'))
        self.assertTrue(is_same('total', '363.00', '-363'))
        self.assertFalse(is_same('total', '363.00', ''))

    def test_separators(self):
        def proposal(untaxed, tax, total):
            return {
                'total_untaxed': untaxed, 'total_tax': tax, 'total': total, 'lines': [
                    {'quantity': '18', 'unit_price': '345000', 'discount_percent': '0'},
                    {'quantity': '1', 'unit_price': '150000', 'discount_percent': '0'},
                ],
            }
        values = proposal('6360.000', '636.000', '6996.000')
        self.assertTrue(correct_separators(values))
        self.assertEqual((values['total_untaxed'], values['total_tax'], values['total']), ('6360000', '636000', '6996000'))
        for untaxed, tax, total in (
            # Nothing to correct, a total that is really wrong, and one that nothing proves.
            ('6360000', '636000', '6996000'), ('6360.000', '636.000', '7996.000'), ('', '', '6996.000'),
            ('6360.000', '', '6996.000'), ('6360000', '636.000', ''), ('6360.00', '636.00', '6996.00'),
        ):
            values = proposal(untaxed, tax, total)
            self.assertFalse(correct_separators(values))
            self.assertEqual((values['total_untaxed'], values['total_tax'], values['total']), (untaxed, tax, total))


@tagged('post_install', '-at_install')
class TestSecondReading(BillAgentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.krafikov_read_twice = True

    def image(self, size=(1200, 1600)):
        content = io.BytesIO()
        Image.new('RGB', size, 'white').save(content, format='PNG')
        return content.getvalue()

    def read(self, second, name='invoice.png', content=None, **values):
        """Read a document with one script for the first reading and another one for the second."""
        self.connection.script = json.dumps({name: self.steps(**values), '*': second})
        bill = self.upload(content or self.image(), name, 'application/pdf' if name.endswith('pdf') else 'image/png')
        self.process()
        self.assertEqual(bill.krafikov_check_state, 'done', bill.sudo().krafikov_check_id.note)
        return bill, bill.sudo().krafikov_check_id

    def report_values(self, number='INV-100', account=IBAN, total='363.00', **tokens):
        return {
            **self.call('report_values', invoice_number=number, vendor_bank_account=account, total=total), **tokens,
        }

    def uncertain(self, run):
        return [entry['field'] for entry in run.proposal['uncertain_fields']]

    def test_same_values(self):
        bill, run = self.read([self.report_values(input_tokens=900, output_tokens=40)])
        self.assertEqual(self.codes(bill), [])
        self.assertEqual((run.input_tokens, run.output_tokens), (900, 40), "Both readings count")
        self.assertEqual(run.tool_log[-1]['tool'], 'report_values')
        usage = self.env['krafikov.ai.usage'].search([('company_id', '=', self.company.id)])
        self.assertEqual(sum(usage.mapped('input_tokens')), 900, "No tokens are counted twice")

    def test_other_number(self):
        bill, run = self.read([self.report_values(number='INV-1000')])
        self.assertEqual(self.codes(bill), ['LOW_CONFIDENCE'])
        self.assertEqual(self.uncertain(run), ['invoice_number'])
        self.assertIn('INV-1000', run.proposal['uncertain_fields'][0]['reason'])
        self.assertEqual(bill.ref, 'INV-100', "The first reading stays")

    def test_second_reading_fails(self):
        for second in ([{'error': 'temporary', 'input_tokens': 70}], [self.call('report_values', total=1)] * 9):
            with self.subTest(second=second[0]):
                _bill, run = self.read(second, invoice_number=f'INV-{len(second)}')
                self.assertEqual(self.uncertain(run), ['invoice_number', 'vendor_bank_account', 'total'])

    def test_switched_off(self):
        self.company.krafikov_read_twice = False
        bill, _run = self.read([])
        self.assertEqual(self.codes(bill), [])

    def test_small_image(self):
        _bill, run = self.read([self.report_values()], content=self.image((800, 770)))
        self.assertEqual(self.uncertain(run), ['document'])

    def pdf(self, number):
        return make_invoice_pdf({
            'title': "Invoice", 'vendor': ["Example Paper BV"], 'buyer': ["Buyer"],
            'info': [("Number", number), ("IBAN", "NL91 ABNA 0417 1643 00")],
            'lines': [("Paper", 4, '50.00', '200.00'), ("Delivery", 1, '100.00', '100.00')],
            'totals': [("Total", '363.00')], 'footer': [],
        })

    def test_pdf_with_text_needs_no_second_reading(self):
        _bill, run = self.read([], name='invoice.pdf', content=self.pdf('INV-100'))
        self.assertEqual(self.uncertain(run), [])
        self.assertNotIn('report_values', [call['tool'] for call in run.tool_log])

    def test_pdf_with_another_number(self):
        _bill, run = self.read([self.report_values(number='INV-1000')], name='invoice.pdf', content=self.pdf('INV-1000'))
        self.assertEqual(self.uncertain(run), ['invoice_number'], "The others are in the text")
