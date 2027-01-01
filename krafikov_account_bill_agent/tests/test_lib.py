from odoo.tests import BaseCase, tagged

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
