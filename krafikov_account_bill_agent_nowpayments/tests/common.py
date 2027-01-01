from datetime import timedelta

from odoo.tests import new_test_user

from odoo.addons.krafikov_account_bill_agent.tests.common import BillAgentCommon
from odoo.addons.krafikov_account_bill_agent.tests.test_wallets import make_address

from .fake_nowpayments import FakeNowPayments

GROUP = 'krafikov_account_bill_agent_nowpayments.group_payout_approver'


class PayoutCommon(BillAgentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.payer = new_test_user(cls.env, 'payer', GROUP, company_id=cls.company.id)
        cls.address = make_address('vendor')
        cls.wallet = cls.make_wallet()
        cls.coin = cls.env.ref('krafikov_account_bill_agent_nowpayments.stablecoin_usdt_tron')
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
            wallet.with_user(cls.approver)._verify(wallet.address, "Called")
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

    def next_bill(self, amount=100, address=None, **values):
        """A bill that was read by the agent, approved and posted. Every one has another number, date and amount."""
        type(self).number += 1
        number = self.number
        proposal = {
            'invoice_number': f'PAY-{number}', 'payment_reference': f'PAY-{number}',
            'invoice_date': str(self.today - timedelta(days=number)),
            'lines': [self.line(quantity='1', unit_price=str(amount), tax_ids=[])],
            'total_untaxed': str(amount), 'total_tax': '0', 'total': str(amount),
            'vendor_wallets': [{
                'address': address or self.address, 'network': 'TRC-20', 'token': 'USDT', 'memo': '',
            }],
            **values,
        }
        bill = self.read_bill(content=self.make_pdf(f'{number}'), **proposal)
        for anomaly in self.anomalies(bill).filtered(lambda a: a.severity == 'blocking'):
            anomaly.with_user(self.approver)._override("Test")
        self.approve(bill)
        bill.action_post()
        return bill

    def prepare(self, bill, wallet=None, coin=None, user=None):
        return self.Payout.with_user(user or self.clerk)._prepare(
            bill.with_user(user or self.clerk), wallet or self.wallet, coin or self.coin,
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
