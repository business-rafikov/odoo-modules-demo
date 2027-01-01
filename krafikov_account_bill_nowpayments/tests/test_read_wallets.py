from unittest.mock import patch

from odoo.tests import Form, tagged

from odoo.addons.krafikov_account_vendor_wallet.tests.common import make_address

from .common import PayoutCommon


@tagged('post_install', '-at_install')
class TestReadWallets(PayoutCommon):
    """What was read on the invoice counts before a payout, whatever a person enters."""

    def read(self, *addresses, network='TRC-20'):
        """Replace what other modules know about the invoice."""
        self.startPatcher(patch.object(
            self.registry['account.move'], '_krafikov_get_read_wallets',
            lambda move: [{'address': address, 'network': network, 'memo': ''} for address in addresses],
        ))

    def found(self, printed=''):
        payout = self.prepare(self.next_bill(), printed=printed)
        self.assertEqual(payout.address, self.address, "The money only ever goes to the saved wallet")
        return [code for code in payout.sudo().anomaly_ids.mapped('code') if code not in ('WALLET_NEW', 'RATE_UNUSUAL')]

    def test_same_wallet(self):
        self.read(self.address)
        self.assertEqual(self.found(), [])

    def test_different_wallet(self):
        self.read(make_address('thief'))
        self.assertEqual(self.found(), ['WALLET_DIFFERS'])

    def test_a_person_cannot_hide_what_was_read(self):
        self.read(make_address('thief'))
        self.assertEqual(self.found(printed=self.address), ['WALLET_DIFFERS'])

    def test_reading_cannot_hide_what_a_person_found(self):
        self.read(self.address)
        self.assertEqual(self.found(printed=make_address('thief')), ['WALLET_DIFFERS'])

    def test_one_of_several_wallets(self):
        self.read(make_address('thief'), self.address)
        self.assertEqual(self.found(), [])

    def test_other_network(self):
        self.read(self.address, network='ERC-20')
        self.assertEqual(self.found(), ['WALLET_DIFFERS'])

    def test_wizard(self):
        bill = self.next_bill()
        wizard = self.env['krafikov.stablecoin.payout.prepare'].with_user(self.payer).with_context(default_move_id=bill.id)
        with Form(wizard) as form:
            self.assertFalse(form.read_wallets)
            form.printed_address = self.address
        self.read(self.address)
        with Form(wizard) as form:
            self.assertEqual(form.read_wallets, f'{self.address} TRC-20')
            with self.assertRaises(AssertionError, msg="Nobody has to type it again"):
                form.printed_address = self.address
