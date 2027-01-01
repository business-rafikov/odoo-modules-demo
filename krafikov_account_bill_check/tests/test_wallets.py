from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.krafikov_account_vendor_wallet.tests.common import make_address

from .common import BillCheckCommon


@tagged('post_install', '-at_install')
class TestWallets(BillCheckCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.address = make_address('vendor')
        cls.other_address = make_address('other')

    def wallet(self, verified=True, **values):
        wallet = self.env['krafikov.partner.wallet'].create({
            'partner_id': self.vendor.id, 'network': 'tron', 'address': self.address, **values,
        })
        if verified:
            wallet.with_user(self.approver)._verify(wallet.address, "Called")
        return wallet

    def printed(self, address=None, **values):
        return [{'address': address or self.address, 'network': 'TRC-20', 'token': 'USDT', 'memo': '', **values}]

    def read(self, **values):
        number = str(self.env['account.move'].search_count([]))
        return self.read_bill(invoice_number=number, content=self.make_pdf(number), vendor_wallets=self.printed(**values))

    def assertWallet(self, bill, *expected):
        found = [(a.code, a.severity) for a in self.anomalies(bill) if a.code.startswith('WALLET')]
        self.assertEqual(sorted(found), sorted(expected))

    def test_wallets_for_other_modules(self):
        """Payouts compare these with the wallet they pay to."""
        bill = self.read(memo='77').with_user(self.clerk)
        wallet, = bill._krafikov_get_read_wallets()
        self.assertEqual((wallet['address'], wallet['network'], wallet['memo']), (self.address, 'TRC-20', '77'))
        self.assertEqual(self.posted_bill()._krafikov_get_read_wallets(), [])

    def test_verified_wallet_is_fine(self):
        self.wallet()
        self.assertWallet(self.read())
        self.assertWallet(self.read(network=''))

    def test_different_wallet(self):
        self.wallet()
        bill = self.read(address=self.other_address)
        self.assertWallet(bill, ('WALLET_CHANGED', 'blocking'))
        evidence = str(self.anomalies(bill).evidence)
        self.assertIn(self.address, evidence)
        self.assertIn(self.other_address, evidence)
        with self.assertRaises(UserError):
            self.approve(bill)

    def test_network_and_memo_belong_to_the_wallet(self):
        address = make_address('evm', 'ethereum')
        self.wallet(network='ethereum', address=address)
        self.assertWallet(self.read(address=address, network='ERC-20'))
        self.assertWallet(self.read(address=address, network='BEP-20'), ('WALLET_CHANGED', 'blocking'))
        self.assertWallet(self.read(address=address, network='ERC-20', memo='77'), ('WALLET_CHANGED', 'blocking'))

    def test_lookalike(self):
        address = make_address('evm', 'ethereum').lower()
        self.wallet(network='ethereum', address=address)
        bill = self.read(address=f'{address[:8]}{"0" * 26}{address[-8:]}', network='ERC20')
        self.assertWallet(bill, ('WALLET_CHANGED', 'blocking'))
        self.assertIn("begins and ends like", self.anomalies(bill).message)

    def test_first_wallet(self):
        self.assertWallet(self.read(), ('WALLET_CHANGED', 'blocking'))
        self.assertIn("paid by bank until now", self.env['krafikov.bill.anomaly'].search([], limit=1).message)
        self.vendor.bank_ids.allow_out_payment = False
        self.assertWallet(self.read(), ('WALLET_CHANGED', 'warning'))
        self.wallet(verified=False)
        self.assertWallet(self.read(), ('WALLET_CHANGED', 'warning'))

    def test_wallet_of_another_vendor(self):
        self.vendor.bank_ids.allow_out_payment = False
        self.wallet(partner_id=self.partner_a.id)
        bill = self.read()
        self.assertWallet(bill, ('WALLET_CHANGED', 'blocking'))
        self.assertIn(self.partner_a.name, str(self.anomalies(bill).mapped('evidence')))

    def test_invalid_address(self):
        self.wallet()
        bill = self.read(address=self.address[:-1] + ('2' if self.address[-1] != '2' else '3'))
        self.assertWallet(bill, ('WALLET_CHANGED', 'blocking'), ('WALLET_INVALID', 'warning'))

    def test_verification_updates_waiting_bills(self):
        wallet = self.wallet(verified=False)
        bill = self.read()
        self.assertWallet(bill, ('WALLET_CHANGED', 'blocking'))
        wallet.with_user(self.approver)._verify(self.address, "Called")
        self.assertWallet(bill)
        self.approve(bill)
