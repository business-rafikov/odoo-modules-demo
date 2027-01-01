from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import BaseCase, TransactionCase, new_test_user, tagged

from odoo.addons.krafikov_account_vendor_wallet.lib.wallets import (
    address_key,
    get_format,
    has_checksum,
    is_valid,
    keccak_256,
    looks_alike,
    parse_network,
)

from .common import make_address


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
class TestVendorWallets(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.address, cls.other_address = make_address('vendor'), make_address('other')
        cls.vendor, cls.other = cls.env['res.partner'].create([{'name': "Example Paper BV"}, {'name': "Other"}])
        cls.clerk = new_test_user(cls.env, 'clerk', 'account.group_account_invoice')
        cls.verifier = new_test_user(cls.env, 'verifier', 'krafikov_account_vendor_wallet.group_wallet_verifier')

    def wallet(self, verified=True, **values):
        wallet = self.env['krafikov.partner.wallet'].create({
            'partner_id': self.vendor.id, 'network': 'tron', 'address': self.address, **values,
        })
        if verified:
            wallet.with_user(self.verifier)._verify(wallet.address, "Called")
        return wallet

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
        verifier = wallet.with_user(self.verifier)
        with self.assertRaises(UserError):
            verifier._verify(self.other_address, "Called")
        with self.assertRaises(UserError):
            verifier._verify(self.address, " ")
        own = self.env['krafikov.partner.wallet'].with_user(self.verifier).create({
            'partner_id': self.vendor.id, 'network': 'tron', 'address': self.other_address,
        })
        with self.assertRaises(UserError):
            own._verify(self.other_address, "Called")
        self.env['res.company'].search([]).krafikov_wallet_separate_verifier = False
        own._verify(self.other_address, "Called")
        self.assertRecordValues(own, [{'verified': True, 'verified_by_id': self.verifier.id}])

    def test_changing_a_wallet_counts_as_entering_it(self):
        wallet = self.wallet(verified=False)
        self.assertEqual(wallet.entered_by_id, self.env.user)
        own = wallet.with_user(self.verifier)
        own.address = self.other_address
        self.assertEqual(wallet.entered_by_id, self.verifier)
        with self.assertRaises(UserError):
            own._verify(self.other_address, "Called")
        with self.assertRaises(AccessError):
            own.entered_by_id = self.clerk

    def test_strictest_company_counts(self):
        lax = self.env['res.company'].create({'name': "Lax", 'krafikov_wallet_separate_verifier': False})
        self.verifier.company_ids |= lax
        own = self.env['krafikov.partner.wallet'].with_user(self.verifier).with_company(lax).create({
            'partner_id': self.vendor.id, 'network': 'tron', 'address': self.address,
        })
        with self.assertRaises(UserError):
            own._verify(self.address, "Called")
        self.vendor.company_id = lax
        own._verify(self.address, "Called")
        self.assertTrue(own.verified)

    def test_verified_wallet_cannot_be_changed(self):
        wallet = self.wallet().with_user(self.clerk)
        for values in ({'address': self.other_address}, {'memo': '1'}, {'partner_id': self.other.id}):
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
        portal = new_test_user(self.env, 'wallet_portal', 'base.group_portal')
        with self.assertRaises(AccessError):
            self.env['krafikov.partner.wallet'].with_user(portal).search([])

    def test_scheduled_jobs_cannot_verify(self):
        with self.assertRaises(AccessError):
            self.wallet(verified=False).with_user(self.env.ref('base.user_root'))._verify(self.address, "Called")

    def test_settings(self):
        view = self.env['res.config.settings'].get_view(self.env.ref('base.res_config_settings_view_form').id)
        self.assertIn('krafikov_wallet_separate_verifier', view['arch'])
