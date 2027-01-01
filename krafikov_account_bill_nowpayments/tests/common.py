from datetime import timedelta

from odoo import Command, fields
from odoo.tests import new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.krafikov_account_vendor_wallet.tests.common import make_address

from .fake_nowpayments import FakeNowPayments

GROUP = 'krafikov_account_bill_nowpayments.group_payout_approver'


class PayoutCommon(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.today = fields.Date.context_today(cls.env.user)
        cls.clerk = new_test_user(cls.env, 'clerk', 'account.group_account_invoice', company_id=cls.company.id)
        cls.verifier = new_test_user(
            cls.env, 'verifier', 'krafikov_account_vendor_wallet.group_wallet_verifier', company_id=cls.company.id,
        )
        cls.vendor = cls.env['res.partner'].create({'name': "Example Paper BV", 'supplier_rank': 1})
        cls.payer = new_test_user(cls.env, 'payer', GROUP, company_id=cls.company.id)
        cls.address = make_address('vendor')
        cls.wallet = cls.make_wallet()
        cls.coin = cls.env.ref('krafikov_account_bill_nowpayments.stablecoin_usdt_tron')
        cls.journal = cls.company_data['default_journal_bank']
        cls.company.krafikov_nowpayments_journal_id = cls.journal
        cls.Payout = cls.env['krafikov.stablecoin.payout']
        cls.number = 0

    @classmethod
    def make_wallet(cls, text='vendor', partner=None, verified=True, **values):
        wallet = cls.env['krafikov.partner.wallet'].create({
            'partner_id': (partner or cls.vendor).id, 'network': 'tron', 'address': make_address(text), **values,
        })
        if verified:
            wallet.with_user(cls.verifier)._verify(wallet.address, "Called")
        return wallet

    def live(self):
        """Work against the local server. Real payments are never made."""
        self.company.krafikov_nowpayments_mode = 'live'
        parameters = self.env['ir.config_parameter'].sudo()
        for name, value in {'api_key': 'secret-key', 'email': 'a@example.com', 'password': 'secret-password'}.items():
            parameters.set_str(self.company._krafikov_nowpayments_key(name), value)
        server = FakeNowPayments()
        self.addCleanup(server.stop)
        return server.start()

    def next_bill(self, amount=100, ref=None, invoice_date=None):
        """A posted bill. Every one has another number, date and amount."""
        type(self).number += 1
        number = self.number
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.vendor.id, 'ref': ref or f'PAY-{number}',
            'invoice_date': invoice_date or self.today - timedelta(days=number),
            'invoice_line_ids': [Command.create({'name': "Paper", 'price_unit': amount, 'tax_ids': []})],
        })
        bill.action_post()
        return bill

    def prepare(self, bill, wallet=None, coin=None, user=None, printed=None, network='tron', memo=''):
        """
        :param printed: address that the person reads on the invoice, by default the one of the wallet
        """
        wallet = wallet or self.wallet
        return self.Payout.with_user(user or self.clerk)._prepare(
            bill.with_user(user or self.clerk), wallet, coin or self.coin,
            {'address': wallet.address if printed is None else printed, 'network': network, 'memo': memo},
        ).sudo(False)

    def blocking(self, payout):
        return sorted(payout.sudo()._get_blocking_anomalies().mapped('code'))

    def accept(self, payout, reason="Called the vendor"):
        for anomaly in payout.sudo()._get_blocking_anomalies():
            anomaly.sudo(False).with_user(self.payer)._override(reason)

    def approve_payout(self, payout, user=None):
        payout = payout.with_user(user or self.payer)
        return payout.with_context(krafikov_seen_fingerprint=payout.fingerprint).action_approve()

    def confirm(self, payout, code='123456', user=None):
        wizard = self.env['krafikov.stablecoin.payout.confirm'].with_user(user or self.payer).create({
            'payout_id': payout.id, 'code': code,
        })
        return wizard.action_confirm()

    def refresh(self):
        self.env['krafikov.stablecoin.payout'].sudo()._cron_refresh()
        self.env.invalidate_all()

    def pay(self, bill, server=None, **values):
        payout = self.prepare(bill, **values)
        self.accept(payout)
        self.approve_payout(payout)
        self.confirm(payout)
        if server:
            server.set_status('FINISHED', hash=f'hash-{payout.id}', fee='1.4')
        self.refresh()
        self.assertEqual(payout.state, 'finished')
        return payout
