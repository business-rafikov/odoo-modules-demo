from odoo.tests import Form, new_test_user, tagged

from odoo.addons.krafikov_account_bill_agent.tests.common import BillAgentCommon
from odoo.addons.krafikov_account_vendor_wallet.tests.common import make_address


@tagged('post_install', '-at_install')
class TestReadWallets(BillAgentCommon):
    """What the agent read on the invoice counts before a payout, whatever a person enters."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.address, cls.forged = make_address('vendor'), make_address('thief')
        cls.wallet = cls.env['krafikov.partner.wallet'].create({
            'partner_id': cls.vendor.id, 'network': 'tron', 'address': cls.address,
        })
        cls.wallet.with_user(cls.approver)._verify(cls.address, "Called")
        cls.coin = cls.env.ref('krafikov_account_bill_nowpayments.stablecoin_usdt_tron')

    def payout(self, *addresses, printed='', network='TRC-20'):
        bill = self.read_bill(vendor_wallets=[
            {'address': address, 'network': network, 'token': 'USDT', 'memo': ''} for address in addresses
        ])
        for anomaly in self.anomalies(bill).filtered(lambda a: a.severity == 'blocking'):
            anomaly.with_user(self.approver)._override("Test")
        self.approve(bill)
        bill.action_post()
        return self.env['krafikov.stablecoin.payout'].with_user(self.clerk)._prepare(
            bill.with_user(self.clerk), self.wallet, self.coin, {'address': printed},
        )

    def found(self, payout):
        return [code for code in payout.sudo().anomaly_ids.mapped('code') if code not in ('WALLET_NEW', 'RATE_UNUSUAL')]

    def test_same_wallet(self):
        self.assertEqual(self.found(self.payout(self.address)), [])

    def test_different_wallet(self):
        payout = self.payout(self.forged)
        self.assertEqual(self.found(payout), ['WALLET_DIFFERS'])
        self.assertEqual(payout.address, self.address)

    def test_a_person_cannot_hide_what_the_agent_read(self):
        self.assertEqual(self.found(self.payout(self.forged, printed=self.address)), ['WALLET_DIFFERS'])

    def test_the_agent_cannot_hide_what_a_person_read(self):
        self.assertEqual(self.found(self.payout(self.address, printed=self.forged)), ['WALLET_DIFFERS'])

    def test_one_of_several_wallets(self):
        self.assertEqual(self.found(self.payout(self.forged, self.address)), [])

    def test_other_network(self):
        self.assertEqual(self.found(self.payout(self.address, network='ERC-20')), ['WALLET_DIFFERS'])

    def test_nothing_read(self):
        self.assertEqual(self.found(self.payout()), ['WALLET_NOT_PRINTED'])
        self.env['krafikov.stablecoin.payout'].search([]).with_user(self.clerk).action_cancel()

    def test_wizard_shows_what_was_read(self):
        bill = self.payout(self.address).move_id
        payer = new_test_user(
            self.env, 'payer', 'krafikov_account_bill_nowpayments.group_payout_approver', company_id=self.company.id,
        )
        wizard = self.env['krafikov.stablecoin.payout.prepare'].with_user(payer).with_context(default_move_id=bill.id)
        with Form(wizard) as form:
            self.assertIn(self.address, form.read_wallets)
