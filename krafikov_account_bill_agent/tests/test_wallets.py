import hashlib

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import BaseCase, tagged

from odoo.addons.krafikov_account_bill_agent.lib.wallets import (
    address_key,
    evm_checksum,
    get_format,
    has_checksum,
    is_valid,
    keccak_256,
    looks_alike,
    parse_network,
    tron_address,
)

from .common import BillAgentCommon


def make_address(text, network='tron'):
    """An address made from a text. Nobody has its key."""
    key = hashlib.sha256(text.encode()).digest()[:20]
    return tron_address(key) if network == 'tron' else evm_checksum('0x' + key.hex())


@tagged('post_install', '-at_install')
class TestWalletLib(BaseCase):

    def test_keccak(self):
        """Published test vectors, and lengths around the size of one block."""
        self.assertEqual(
            keccak_256(b'').hex(), 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470',
        )
        self.assertEqual(
            keccak_256(b'abc').hex(), '4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45',
        )
        self.assertEqual(len({keccak_256(b'a' * length) for length in (134, 135, 136, 137, 272)}), 5)

    def test_evm(self):
        # Examples of the EIP-55 specification.
        for address in (
            '0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed', '0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359',
            '0xdbF03B407c01E7cD3CBea99509d93f8DDDC8C6FB', '0xD1220A0cf47c7B9Be7A2E6BA89F429762e7b9aDb',
        ):
            self.assertTrue(is_valid(address, 'ethereum'))
            self.assertTrue(has_checksum(address))
            self.assertTrue(is_valid(address.lower(), 'bsc'))
            self.assertFalse(has_checksum(address.lower()))
            self.assertFalse(is_valid(address, 'tron'))
            self.assertEqual(address_key(address), address_key(address.lower()))
        self.assertIsNone(get_format('0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAeD'), "Wrong capital letter")
        self.assertIsNone(get_format('0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAe'), "Too short")

    def test_tron_and_solana(self):
        address = make_address('x')
        self.assertEqual((len(address), address[0], get_format(address)), (34, 'T', 'tron'))
        self.assertTrue(is_valid(f' {address[:10]} {address[10:]}\n', 'tron'))
        for position in (1, 15, 33):
            wrong = address[:position] + ('2' if address[position] != '2' else '3') + address[position + 1:]
            self.assertIsNone(get_format(wrong), "One wrong character")
        self.assertNotEqual(address_key(address), address_key(address.swapcase()))
        self.assertTrue(is_valid('11111111111111111111111111111111', 'solana'))
        for wrong in ('', 'NL91ABNA0417164300', 'O' * 34, 'bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq'):
            self.assertIsNone(get_format(wrong))

    def test_names_and_lookalikes(self):
        for text, network in {
            'TRC-20': 'tron', 'TRON (TRC20)': 'tron', 'erc20': 'ethereum', 'BEP-20': 'bsc', 'BNB Smart Chain': 'bsc',
            'Polygon PoS': 'polygon', 'Solana': 'solana', 'Bitcoin': '', '': '',
        }.items():
            self.assertEqual(parse_network(text), network, text)
        self.assertTrue(looks_alike('0xabcd' + '1' * 32 + 'dcba', '0xABCD' + '2' * 32 + 'DCBA'))
        self.assertFalse(looks_alike('0xabcd' + '1' * 36, '0xabcd' + '1' * 36))
        self.assertFalse(looks_alike(make_address('a'), make_address('b')))


@tagged('post_install', '-at_install')
class TestWallets(BillAgentCommon):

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
        self.assertIn("paid by bank until now", self.env['krafikov.bill.agent.anomaly'].search([], limit=1).message)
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

    def test_who_can_verify(self):
        wallet = self.wallet(verified=False)
        with self.assertRaises(AccessError):
            wallet.with_user(self.clerk)._verify(self.address, "x")
        with self.assertRaises(AccessError):
            wallet.with_user(self.clerk).verified = True
        with self.assertRaises(AccessError):
            wallet.with_user(self.clerk).with_context(default_verified=True).create({
                'partner_id': self.vendor.id, 'network': 'tron', 'address': self.other_address,
            })
        approver = wallet.with_user(self.approver)
        with self.assertRaises(UserError):
            approver._verify(self.other_address, "Called")
        with self.assertRaises(UserError):
            approver._verify(self.address, " ")
        self.company.krafikov_bill_separate_approver = True
        own = self.env['krafikov.partner.wallet'].with_user(self.approver).create({
            'partner_id': self.vendor.id, 'network': 'tron', 'address': self.other_address,
        })
        with self.assertRaises(UserError):
            own._verify(self.other_address, "Called")

    def test_verified_wallet_cannot_be_changed(self):
        wallet = self.wallet().with_user(self.clerk)
        for values in ({'address': self.other_address}, {'memo': '1'}, {'partner_id': self.partner_a.id}):
            with self.assertRaises(UserError):
                wallet.write(values)
        with self.assertRaises(UserError):
            wallet.unlink()
        wallet.active = False
        self.assertFalse(wallet.verified)
        wallet.active = True
        self.assertFalse(wallet.verified)

    def test_address_must_be_valid(self):
        for values in ({'address': 'T123'}, {'network': 'ethereum'}):
            with self.assertRaises(ValidationError):
                self.wallet(verified=False, **values)

    def test_portal_sees_no_wallet(self):
        self.wallet()
        portal = self.env['res.users'].search([('share', '=', True), ('active', '=', True)], limit=1) \
            or self._create_new_portal_user()
        with self.assertRaises(AccessError):
            self.env['krafikov.partner.wallet'].with_user(portal).search([])
