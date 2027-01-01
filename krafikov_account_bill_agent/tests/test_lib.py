from datetime import date

from odoo.tests import BaseCase, tagged

from odoo.addons.krafikov_account_bill_agent.lib.calendars import to_gregorian
from odoo.addons.krafikov_account_bill_agent.lib.matching import (
    normalize_code,
    same_name,
    same_vat,
    to_ascii_digits,
)
from odoo.addons.krafikov_account_bill_agent.lib.proposal import ProposalError, clean_proposal


@tagged('post_install', '-at_install')
class TestLib(BaseCase):

    def proposal(self, **values):
        return {
            'document_type': 'invoice', 'vendor_id': 0, 'vendor_name': "A", 'vendor_vat': '', 'vendor_bank_account': '',
            'invoice_number': '1', 'currency': 'eur', 'payment_reference': '', 'purchase_order_reference': '',
            'invoice_date': '2026-12-01', 'due_date': '', 'total_untaxed': '', 'total_tax': '', 'total': '10',
            'lines': [{
                'description': "x", 'quantity': '1', 'unit_price': '10', 'discount_percent': '', 'tax_ids': [],
                'account_id': 0,
            }],
            'vendor_wallets': [], 'uncertain_fields': [], 'observations': [], **values,
        }

    def test_same_name(self):
        for first, second in [
            ("Example Paper BV", "EXAMPLE PAPER B.V."),
            ("Papelaria São João, Lda.", "PAPELARIA SAO JOAO LDA"),
            ("ООО «Северный Ветер»", "Северный ветер, ООО"),
            ("شركة النور للتجارة ذ.م.م.", "النور للتجاره"),
            ("أحمد للتجارة", "احمد للتجارة"),
            ("አዲስ ወረቀት ኃ.የተ.የግ.ማ.", "አዲስ ወረቀት"),
            ("上海华信纸业有限公司", "上海华信纸业"),
            ("ရွှေစက္ကူ ကုမ္ပဏီလီမိတက်", "ရွှေစက္ကူ"),
            ("தமிழ் காகித நிறுவனம் பிரைவேட் லிமிடெட்", "தமிழ் காகித நிறுவனம்"),
            ("Công ty TNHH Giấy Đông Á", "CONG TY TNHH GIAY DONG A"),
        ]:
            with self.subTest(first):
                self.assertTrue(same_name(first, second))

    def test_different_names(self):
        for first, second in [
            ("Example Paper BV", "Sample Metal BV"),
            ("Acme", "Acne"),
            ("ООО «Северный Ветер»", "ООО «Южный Берег»"),
            # One sign makes another company.
            ("上海华信科技贸易有限公司", "上海华新科技贸易有限公司"),
            ("شركة النور للتجارة", "شركة الأمل للبناء"),
            # Only vowel signs differ.
            ("கலா", "கிலி"),
            ("", ""),
            ("GmbH", "BV"),
        ]:
            with self.subTest(first):
                self.assertFalse(same_name(first, second))

    def test_codes(self):
        self.assertEqual(normalize_code("sa03 8000-0000"), 'SA0380000000')
        self.assertEqual(normalize_code("SA٠٣ ٨٠٠٠"), 'SA038000')
        self.assertEqual(to_ascii_digits("၀၁၂ ௩ ４ ५"), "012 3 4 5")
        self.assertTrue(same_vat('BE0477472701', '0477.472.701'))
        self.assertFalse(same_vat('BE0477472701', 'NL0477472701'))
        self.assertFalse(same_vat('', ''))

    def test_calendars(self):
        for arguments, expected in [
            # New year of 2016 and 2019; 2015 was a leap year, so 2016 began a day later.
            (('ethiopian', 2016, 1, 1), date(2023, 9, 12)),
            (('ethiopian', 2019, 1, 1), date(2026, 9, 11)),
            (('ethiopian', 2015, 13, 6), date(2023, 9, 11)),
            (('hijri', 1447, 9, 1), date(2026, 2, 18)),
            (('minguo', 115, 12, 31), date(2026, 12, 31)),
        ]:
            self.assertEqual(to_gregorian(*arguments), expected)
        for arguments in [('ethiopian', 2016, 13, 6), ('ethiopian', 2016, 14, 1), ('hijri', 1447, 13, 1), ('x', 1, 1, 1)]:
            with self.assertRaises(ValueError):
                to_gregorian(*arguments)

    def test_clean_proposal(self):
        result = clean_proposal(self.proposal(total='١٢٣٤٫٥٠', invoice_number='၀၀၈', invoice_date='2026-12-01'))
        self.assertEqual((result['total'], result['invoice_number'], result['currency']), ('1234.50', '008', 'EUR'))
        line = self.proposal()['lines'][0]
        for values in [
            {'vendor_id': 5}, {'vendor_id': True}, {'total': '1.234,50'}, {'total': 'NaN'}, {'total': '1e20'},
            {'invoice_date': '01/12/2026'}, {'document_type': 'x'}, {'lines': []}, {'lines': 'x'},
            {'lines': [{**line, 'tax_ids': [9]}]}, {'lines': [{**line, 'account_id': 9}]},
            {'lines': [{**line, 'discount_percent': '101'}]}, {'lines': [{**line, 'quantity': ''}]},
            {'lines': [line] * 201}, {'observations': ['x' * 501]},
        ]:
            with self.subTest(values), self.assertRaises(ProposalError):
                clean_proposal(self.proposal(**values), vendor_ids={1}, tax_ids={2}, account_ids={3})
        with self.assertRaisesRegex(ProposalError, "Missing: total"):
            clean_proposal({name: value for name, value in self.proposal().items() if name != 'total'})

    def test_credit_note_amounts_are_positive(self):
        line = self.proposal()['lines'][0]
        for values in ({'quantity': '-1'}, {'unit_price': '-10'}):
            result = clean_proposal(self.proposal(document_type='credit_note', total='-10', lines=[{**line, **values}]))
            self.assertEqual(
                (result['total'], result['lines'][0]['quantity'], result['lines'][0]['unit_price']), ('10', '1', '10'),
            )
