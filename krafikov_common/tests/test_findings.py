from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestFindings(TransactionCase):

    def test_signature_depends_only_on_the_facts(self):
        def sign(code, key, message, severity='warning'):
            finding = self.env['krafikov.finding.rules']._finding(code, severity, key, message, ("Total", 10, None))
            self.assertEqual(finding['evidence'], [{'label': "Total", 'expected': '10', 'found': ''}])
            return self.env['krafikov.finding']._get_signature(finding)

        signature = sign('TOTAL', [10, 12], "Different total")
        self.assertEqual(signature, sign('TOTAL', [10, 12], "The same in another language"))
        self.assertNotEqual(signature, sign('TOTAL', [10, 13], "Different total"))
        self.assertNotEqual(signature, sign('OTHER', [10, 12], "Different total"))
        self.assertNotEqual(signature, sign('TOTAL', [10, 12], "Different total", 'blocking'))
