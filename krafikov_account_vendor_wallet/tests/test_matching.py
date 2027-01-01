from odoo.tests import BaseCase, tagged

from odoo.addons.krafikov_account_vendor_wallet.lib.matching import (
    normalize_code,
    same_name,
    same_vat,
    to_ascii_digits,
)


@tagged('post_install', '-at_install')
class TestMatching(BaseCase):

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
