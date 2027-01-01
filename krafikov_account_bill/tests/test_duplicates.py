from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestDuplicates(AccountTestInvoicingCommon):

    def _bill(self, ref=False, content=None, partner=None, **values):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': (partner or self.partner_a).id, 'ref': ref, **values,
        })
        if content:
            bill.import_source_attachment_id = self.env['ir.attachment'].create({
                'name': 'a.pdf', 'raw': content, 'res_model': 'account.move', 'res_id': bill.id,
            })
        return bill

    def _find(self, bill):
        return self.env['krafikov.finding.rules']._find_same_documents(bill)

    def test_same_number(self):
        bill = self._bill('INV-100')
        same = self._bill('inv 100') + self._bill('INV/١٠٠', move_type='in_receipt')
        self._bill('INV-101')
        self._bill('INV-100', partner=self.partner_b)
        self._bill('INV-100', move_type='in_refund')
        self._bill('INV-100').button_cancel()
        self.assertEqual(self._find(bill), same)
        self.assertFalse(self._find(self._bill()), "Bills without a number are not the same")

    def test_same_file(self):
        bill = self._bill('1', b'content')
        same = self._bill('2', b'content', self.partner_b)
        self._bill('3', b'other content')
        self.assertEqual(self._find(bill), same)

    def test_nothing_is_read_without_other_modules(self):
        self.assertEqual(self._bill('1')._krafikov_get_read_wallets(), [])

    def test_description(self):
        bill = self._bill('INV-100', invoice_date='2026-12-01')
        text = self.env['krafikov.finding.rules']._describe_bill(bill)
        self.assertIn('INV-100 · 2026-12-01', text)
