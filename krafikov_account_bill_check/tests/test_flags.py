from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import BillCheckCommon


@tagged('post_install', '-at_install')
class TestFlags(BillCheckCommon):

    def test_rules(self):
        """Severity, number of anomalies and amount decide together."""
        self.company.write({
            'krafikov_flag_count': 3, 'krafikov_flag_amount': 1000, 'krafikov_flag_amount_always': 8000,
        })
        for severities, amount, flag in (
            ([], 0, False),
            ([], 7999, False),
            ([], 8000, 'yellow'),
            (['info'], 10, False),
            (['info'] * 5, 10, False),
            (['info'], 1000, 'yellow'),
            (['warning'], 999.99, 'yellow'),
            (['warning'], 1000, 'red'),
            (['warning', 'info', 'warning'], 10, 'yellow'),
            (['warning'] * 3, 10, 'red'),
            (['blocking'], 10, 'red'),
            (['info', 'blocking', 'warning'], 9000, 'red'),
        ):
            with self.subTest(severities=severities, amount=amount):
                self.assertEqual(self.company._krafikov_get_flag(severities, amount), flag)
        self.company.write({'krafikov_flag_count': 0, 'krafikov_flag_amount': 0, 'krafikov_flag_amount_always': 0})
        self.assertFalse(self.company._krafikov_get_flag([], 10**9))
        self.assertEqual(self.company._krafikov_get_flag(['warning'] * 9, 10**9), 'yellow')
        with self.assertRaises(ValidationError):
            self.company.krafikov_flag_count = -1

    def test_flag_follows_the_bill(self):
        """The flag is set when the agent has read the bill, and disappears when the anomaly is solved."""
        bill = self.read_bill(total='400.00')
        self.assertEqual((bill.krafikov_severity, bill.krafikov_flag), ('blocking', 'red'))
        self.assertEqual(bill.krafikov_panel['flag'], 'red')
        self.anomalies(bill).filtered(lambda a: a.severity == 'blocking').with_user(self.approver)._override("Agreed")
        self.assertFalse(bill.krafikov_flag)

    def test_new_rules_apply_to_waiting_bills(self):
        waiting = self.read_bill(content=self.make_pdf('1'))
        posted = self.read_bill(content=self.make_pdf('2'), invoice_number='INV-2', invoice_date=str(self.today))
        self.approve(posted)
        posted.action_post()
        self.assertFalse(waiting.krafikov_flag)
        settings = self.env['res.config.settings'].create({'krafikov_flag_amount_always': 363})
        settings.execute()
        self.assertEqual(waiting.krafikov_flag, 'yellow')
        self.assertFalse(posted.krafikov_flag)
        self.company.krafikov_flag_amount_always = 364
        self.assertFalse(waiting.krafikov_flag, "Below the new limit")

    def test_users_cannot_change_the_flag(self):
        bill = self.read_bill()
        with self.assertRaises(AccessError):
            bill.with_user(self.approver).krafikov_flag = 'red'

    def test_flag_does_not_block(self):
        self.company.krafikov_flag_amount_always = 1
        bill = self.read_bill()
        self.assertEqual(bill.krafikov_flag, 'yellow')
        self.approve(bill)
        bill.action_post()
        self.assertEqual(bill.state, 'posted')
