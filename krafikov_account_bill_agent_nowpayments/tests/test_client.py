from datetime import date
from decimal import Decimal

from odoo.tests import BaseCase, tagged

from odoo.addons.krafikov_account_bill_agent_nowpayments.lib.nowpayments import (
    NowPaymentsClient,
    PayoutRefusedError,
    PayoutUncertainError,
)

from .fake_nowpayments import FakeNowPayments


@tagged('post_install', '-at_install')
class TestNowPaymentsClient(BaseCase):

    def setUp(self):
        super().setUp()
        self.server = FakeNowPayments().start()
        self.addCleanup(self.server.stop)
        self.client = NowPaymentsClient('secret-key', 'a@example.com', 'secret-password')

    def create(self):
        return self.client.create_payout('Taddress', '', 'usdttrc20', Decimal('12.345678'), 'our-id', 'SCP/1')

    def test_payout_request(self):
        self.create()
        (_method, path, login, _headers), (_method2, path2, body, headers) = self.server.requests
        self.assertEqual((path, path2), ('/auth', '/payout'))
        self.assertEqual(login, {'email': 'a@example.com', 'password': 'secret-password'})
        self.assertEqual(body, {'withdrawals': [{
            'address': 'Taddress', 'currency': 'usdttrc20', 'amount': 12.345678,
            'unique_external_id': 'our-id', 'payout_description': 'SCP/1',
        }]})
        self.assertEqual(headers['authorization'], 'Bearer secret-token')
        self.assertEqual(headers['x-api-key'], 'secret-key')

    def test_certain_and_uncertain_failures(self):
        for answer, error in (
            ((400, {'message': "Bad"}), PayoutRefusedError),
            ((401, b'no json'), PayoutRefusedError),
            ((429, {}), PayoutRefusedError),
            ((408, {}), PayoutUncertainError),
            ((500, {}), PayoutUncertainError),
            ((307, b''), PayoutUncertainError),
            ((200, b'no json'), PayoutUncertainError),
            ((200, [1]), PayoutUncertainError),
            ((200, 'drop'), PayoutUncertainError),
        ):
            with self.subTest(answer=answer):
                self.server.answers['POST', '/payout'] = answer
                self.server.requests.clear()
                with self.assertRaises(error):
                    self.create()
                self.assertEqual(self.server.paths().count('/payout'), 1, "A payout is never requested twice")
                self.assertNotIn('/balance', self.server.paths('POST') + self.server.paths('GET'))

    def test_failed_login_is_certain(self):
        for answer in ((500, {}), (200, {}), (403, {'message': "Wrong"})):
            self.server.answers['POST', '/auth'] = answer
            with self.assertRaises(PayoutRefusedError):
                self.create()
        self.assertNotIn('/payout', self.server.paths())

    def test_secrets_do_not_leak(self):
        self.server.answers['POST', '/payout'] = (
            400, {'message': "secret-key secret-password secret-token a@example.com wrong"},
        )
        with self.assertRaises(PayoutRefusedError) as caught:
            self.create()
        self.assertNotIn('secret', str(caught.exception))
        self.assertNotIn('example.com', str(caught.exception))

    def test_missing_credentials(self):
        with self.assertRaises(PayoutRefusedError):
            NowPaymentsClient('key', '', 'password')

    def test_checks_before_the_payout(self):
        def check(amount='100'):
            self.client.check_payout('T', '', 'usdttrc20', Decimal(amount), Decimal(1))
        check()
        with self.assertRaisesRegex(PayoutRefusedError, "smallest"):
            check('9.99')
        with self.assertRaisesRegex(PayoutRefusedError, "balance"):
            check('4999.5')
        self.server.answers['POST', '/payout/validate-address'] = (400, {'message': "Invalid address"})
        with self.assertRaisesRegex(PayoutRefusedError, "Invalid address"):
            check()
        self.assertNotIn('/payout', self.server.paths())

    def test_lookup(self):
        self.assertIsNone(self.client.find_payout('our-id', date(2027, 1, 1)))
        self.create()
        self.assertEqual(self.client.find_payout('our-id', date(2027, 1, 1))['batch_withdrawal_id'], '5000')
        self.assertIsNone(self.client.find_payout('other', date(2027, 1, 1)))
        self.server.answers['GET', '/payout'] = (200, {'payouts': [{}] * 50})
        with self.assertRaises(PayoutUncertainError):
            self.client.find_payout('our-id', date(2027, 1, 1))
