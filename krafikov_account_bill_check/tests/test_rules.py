from datetime import timedelta

from odoo import Command
from odoo.tests import tagged

from .common import IBAN, OTHER_IBAN, VAT, BillCheckCommon


@tagged('post_install', '-at_install')
class TestRules(BillCheckCommon):

    def assertAnomaly(self, bill, code, severity):
        self.assertEqual([(a.code, a.severity) for a in self.anomalies(bill)], [(code, severity)])

    def test_duplicate_reference(self):
        first = self.posted_bill(ref='INV-100', invoice_date=self.today - timedelta(days=5))
        bill = self.read_bill()
        self.assertAnomaly(bill, 'DUPLICATE', 'blocking')
        self.assertIn(first.name, str(self.anomalies(bill).evidence))

    def test_duplicate_file(self):
        self.read_bill()
        bill = self.read_bill(invoice_number='INV-200')
        self.assertAnomaly(bill, 'DUPLICATE', 'blocking')
        bill = self.read_bill(invoice_number='INV 200', content=self.make_pdf('Other'))
        self.assertAnomaly(bill, 'DUPLICATE', 'blocking')
        bill = self.read_bill(invoice_number='INV-300', content=self.make_pdf('Another'))
        self.assertAnomaly(bill, 'DUPLICATE', 'warning')

    def test_bank_account(self):
        bill = self.read_bill(vendor_bank_account=OTHER_IBAN)
        self.assertAnomaly(bill, 'BANK_CHANGED', 'blocking')
        self.assertIn(IBAN, str(self.anomalies(bill).evidence))
        self.vendor.bank_ids.allow_out_payment = False
        bill.button_cancel()
        bill = self.read_bill(content=self.make_pdf('2'), invoice_number='2')
        self.assertAnomaly(bill, 'BANK_CHANGED', 'warning')

    def test_severity_rises_when_more_is_known(self):
        self.vendor.bank_ids.allow_out_payment = False
        bill = self.read_bill(vendor_bank_account=OTHER_IBAN)
        self.assertAnomaly(bill, 'BANK_CHANGED', 'warning')
        self.vendor.bank_ids.allow_out_payment = True
        bill._krafikov_refresh_checks()
        opened = self.anomalies(bill).filtered(lambda anomaly: anomaly.state == 'open')
        self.assertEqual([(a.code, a.severity) for a in opened], [('BANK_CHANGED', 'blocking')])

    def test_account_used_before_is_known(self):
        self.vendor.bank_ids.allow_out_payment = False
        self.posted_bill(partner_bank_id=self.vendor.bank_ids.id)
        self.assertEqual(self.codes(self.read_bill()), [])

    def test_totals(self):
        for name, values in {
            'wrong total': {'total': '400.00'},
            'wrong sum': {'total_untaxed': '310.00', 'total_tax': '63.00', 'total': '363.00'},
            'missing line': {'lines': [self.line()]},
        }.items():
            with self.subTest(name):
                bill = self.read_bill(content=self.make_pdf(name), invoice_number=name, **values)
                self.assertAnomaly(bill, 'TOTAL_MISMATCH', 'blocking')
            bill.button_cancel()
        bill = self.read_bill(content=self.make_pdf('r'), invoice_number='r', total='363.01', total_tax='63.01')
        self.assertEqual(self.codes(bill), [], "Rounding")

    def test_unknown_vendor(self):
        bill = self.read_bill(vendor_id=0, vendor_name="New One", vendor_vat='', vendor_bank_account='')
        self.assertAnomaly(bill, 'VENDOR_UNKNOWN', 'blocking')
        bill.partner_id = self.vendor
        self.assertEqual(self.codes(bill), [])
        self.assertEqual(self.codes(bill, 'corrected'), ['VENDOR_UNKNOWN'])

    def test_vendor_without_evidence(self):
        bill = self.read_bill(vendor_name="Somebody Else", vendor_vat='', vendor_bank_account='')
        self.assertAnomaly(bill, 'VENDOR_UNKNOWN', 'blocking')

    def test_vat(self):
        bill = self.read_bill(vendor_vat='BE0403170701')
        self.assertAnomaly(bill, 'VAT_MISMATCH', 'warning')
        self.vendor.vat = False
        bill.button_cancel()
        bill = self.read_bill(content=self.make_pdf('2'), invoice_number='2', vendor_vat='BE0477472702')
        self.assertAnomaly(bill, 'VAT_MISMATCH', 'warning')
        self.vendor.vat = VAT
        bill.button_cancel()
        bill = self.read_bill(content=self.make_pdf('3'), invoice_number='3', vendor_vat='0477.472.701')
        self.assertEqual(self.codes(bill), [])

    def test_unusual_amount(self):
        for number in range(3):
            self.posted_bill(ref=f'OLD-{number}', invoice_date=self.today - timedelta(days=40 + number))
        self.assertEqual(self.codes(self.read_bill()), [])
        bill = self.read_bill(
            content=self.make_pdf('2'), invoice_number='2', lines=[self.line(unit_price='1000')],
            total_untaxed='4000', total_tax='840', total='4840',
        )
        self.assertAnomaly(bill, 'AMOUNT_UNUSUAL', 'warning')

    def test_dates(self):
        for name, values in {
            'future': {'invoice_date': str(self.today + timedelta(days=3))},
            'old': {'invoice_date': str(self.today - timedelta(days=400))},
            'due': {'due_date': str(self.today - timedelta(days=10))},
        }.items():
            with self.subTest(name):
                bill = self.read_bill(content=self.make_pdf(name), invoice_number=name, **values)
                self.assertAnomaly(bill, 'DATE_SUSPICIOUS', 'warning')
            bill.button_cancel()

    def test_acceptance_ends_when_the_facts_change(self):
        bill = self.read_bill(total='400.00')
        anomaly = self.anomalies(bill)
        anomaly.with_user(self.approver)._override("Agreed with the vendor")
        self.assertEqual(self.codes(bill, 'overridden'), ['TOTAL_MISMATCH'])
        bill.invoice_line_ids[0].price_unit = 51
        bill.write({'invoice_line_ids': [Command.update(bill.invoice_line_ids[0].id, {'price_unit': 52})]})
        self.assertEqual(self.codes(bill), ['TOTAL_MISMATCH'])
        self.assertNotIn(anomaly, self.anomalies(bill))
