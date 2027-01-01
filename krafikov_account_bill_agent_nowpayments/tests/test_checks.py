from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from odoo.addons.krafikov_account_bill_agent.tests.test_wallets import make_address

from .common import PayoutCommon


@tagged('post_install', '-at_install')
class TestPayoutChecks(PayoutCommon):
    """Simulated payouts are enough here, because the checks are the same."""

    def test_first_payment_then_none(self):
        """a) The wallet is new."""
        first = self.prepare(self.next_bill())
        self.assertEqual(self.blocking(first), ['WALLET_NEW'])
        with self.assertRaisesRegex(UserError, "Blocking anomalies"):
            self.approve_payout(first)
        self.accept(first)
        self.approve_payout(first)
        self.confirm(first)
        self.refresh()
        self.assertEqual(first.state, 'finished')
        second = self.prepare(self.next_bill())
        self.assertEqual(second.anomaly_ids.mapped('code'), [])

    def test_changed_since_last_payment(self):
        """a) The wallet changed since the last payment, although the new one is verified."""
        self.pay(self.next_bill())
        wallet = self.make_wallet('new')
        payout = self.prepare(self.next_bill(address=wallet.address), wallet=wallet)
        self.assertEqual(self.blocking(payout), ['WALLET_CHANGED'])
        text = payout.anomaly_ids.evidence_text
        self.assertIn(self.address, text)
        self.assertIn(wallet.address, text)

    def test_invoice_differs_from_saved_wallet(self):
        """b) The wallet on the invoice differs from the saved one. The saved one is used, never the printed one."""
        self.pay(self.next_bill())
        payout = self.prepare(self.next_bill(address=make_address('thief')))
        self.assertEqual(self.blocking(payout), ['WALLET_DIFFERS'])
        self.assertEqual(payout.address, self.address)

    def test_other_network_on_the_invoice(self):
        self.pay(self.next_bill())
        payout = self.prepare(self.next_bill(vendor_wallets=[
            {'address': self.address, 'network': 'ERC-20', 'token': 'USDT', 'memo': ''},
        ]))
        self.assertEqual(self.blocking(payout), ['WALLET_DIFFERS'])

    def test_no_wallet_on_the_invoice(self):
        self.pay(self.next_bill())
        payout = self.prepare(self.next_bill(vendor_wallets=[]))
        self.assertEqual(self.blocking(payout), [])
        self.assertEqual(payout.anomaly_ids.mapped('code'), ['WALLET_NOT_PRINTED'])

    def test_duplicate_of_a_paid_bill(self):
        """c) A bill with the same number was paid by bank."""
        self.pay(self.next_bill())
        paid = self.next_bill(amount=70)
        self.assertEqual(self.blocking(self.prepare(paid)), [])
        self.env['krafikov.stablecoin.payout'].search([('move_id', '=', paid.id)]).with_user(self.clerk).action_cancel()
        again = self.next_bill(amount=75, invoice_number=paid.ref)
        payout = self.prepare(again)
        self.assertEqual(self.blocking(payout), [], "The other one is not paid yet")
        self._register_payment(paid)
        # It was clean when it was prepared. The approval looks again.
        self.assertEqual(self.approve_payout(payout)['tag'], 'display_notification')
        self.assertEqual(payout.state, 'to_approve')
        self.assertEqual(self.blocking(payout), ['DUPLICATE_PAID'])
        with self.assertRaisesRegex(UserError, "Blocking anomalies"):
            self.approve_payout(payout)

    def _register_payment(self, bill):
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=bill.ids).create({
            'journal_id': self.journal.id,
        })._create_payments()
        self.assertIn(bill.payment_state, ('paid', 'in_payment'))

    def test_duplicate_by_amount_and_date(self):
        """c) Another number, but the same vendor, amount and date as a payout."""
        first = self.next_bill()
        self.pay(first)
        payout = self.prepare(self.next_bill(invoice_date=str(first.invoice_date)))
        self.assertEqual(self.blocking(payout), ['DUPLICATE_PAID'])

    def test_same_bill_twice(self):
        bill = self.next_bill()
        self.pay(bill)
        self.assertEqual(bill.payment_state, 'not_paid', "A simulation pays nothing")
        self.assertEqual(self.blocking(self.prepare(bill)), ['DUPLICATE_PAID'])

    def test_shared_wallet(self):
        self.pay(self.next_bill())
        self.make_wallet(partner=self.partner_a, verified=False)
        self.assertEqual(self.blocking(self.prepare(self.next_bill())), ['WALLET_SHARED'])

    def test_simulation_is_no_history_for_live(self):
        self.pay(self.next_bill())
        self.live()
        self.assertEqual(self.blocking(self.prepare(self.next_bill())), ['WALLET_NEW'])

    def test_rate(self):
        server = self.live()
        self.pay(self.next_bill(), server)
        server.rate = 1.03
        payout = self.prepare(self.next_bill())
        self.assertEqual(self.blocking(payout), ['RATE_UNUSUAL'])
        server.rate = 1.01
        payout.with_user(self.clerk).action_refresh_quote()
        self.assertEqual(self.blocking(payout), [])
        self.assertEqual(payout.anomaly_ids.state, 'corrected')

    def test_accepting_needs_reason_and_right(self):
        payout = self.prepare(self.next_bill())
        anomaly = payout.anomaly_ids
        with self.assertRaises(UserError):
            anomaly.with_user(self.payer)._override("  ")
        for user in (self.clerk, self.approver):
            with self.assertRaises(AccessError):
                anomaly.with_user(user)._override("Fine")
        wizard = self.env['krafikov.bill.agent.reason'].with_user(self.payer).with_context(
            **anomaly.with_user(self.payer).action_override()['context'],
        ).create({'reason': "Called +32 2 000 00 00"})
        self.assertEqual(wizard.message, anomaly.message)
        wizard.action_confirm()
        self.assertEqual((anomaly.state, anomaly.resolved_by_id), ('overridden', self.payer))
        self.assertIn("Called +32", ' '.join(payout.message_ids.mapped('body')))
