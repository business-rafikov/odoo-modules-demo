from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .common import PayoutCommon


@tagged('post_install', '-at_install')
class TestPayoutViews(PayoutCommon):

    def test_prepare_wizard(self):
        bill = self.next_bill().with_user(self.clerk)
        self.assertTrue(bill.krafikov_can_prepare_payout)
        action = bill.action_krafikov_prepare_payout()
        with Form(self.env[action['res_model']].with_user(self.clerk).with_context(**action['context'])) as form:
            self.assertEqual(form.wallet_id, self.wallet)
            self.assertEqual(form.coin_id, self.coin)
            form.printed_address = f'  {self.address[:9]} {self.address[9:]}'
        payout = self.Payout.browse(form.record.action_prepare()['res_id'])
        self.assertEqual(payout.move_id, bill)
        self.assertEqual(payout.printed_address, self.address)
        self.assertEqual(self.blocking(payout), ['WALLET_NEW'])
        bill.invalidate_recordset()
        self.assertFalse(bill.krafikov_can_prepare_payout)
        self.assertEqual(bill.action_krafikov_open_payouts()['res_id'], payout.id)
        for user in (self.clerk, self.payer):
            Form(payout.with_user(user))

    def test_anomalies_of_the_bill_only_inform(self):
        payout = self.prepare(self.next_bill())
        self.assertEqual((payout.bill_open_count, payout.bill_accepted_count), (0, 0))
        self.startPatcher(patch.object(
            self.registry['account.move'], '_krafikov_count_anomalies', lambda move: {'open': 2, 'accepted': 1},
        ))
        payout.invalidate_recordset()
        with Form(payout.with_user(self.payer)) as form:
            self.assertEqual((form.bill_open_count, form.bill_accepted_count), (2, 1))
        self.accept(payout)
        self.approve_payout(payout)
        self.assertEqual(payout.state, 'code')

    def test_several_wallets_need_a_choice(self):
        self.make_wallet('second')
        bill = self.next_bill()
        wizard = self.env['krafikov.stablecoin.payout.prepare'].new({'move_id': bill.id})
        self.assertFalse(wizard.wallet_id)

    def test_settings(self):
        """The settings page stores everything per company, and only administrators see the credentials."""
        settings = self.env['res.config.settings'].create({
            'krafikov_nowpayments_mode': 'live', 'krafikov_payout_limit': 50,
            'krafikov_nowpayments_api_key': ' key ', 'krafikov_nowpayments_email': 'a@example.com',
            'krafikov_nowpayments_password': 'pass word',
        })
        settings.execute()
        self.assertEqual((self.company.krafikov_nowpayments_mode, self.company.krafikov_payout_limit), ('live', 50))
        self.assertEqual(self.env['res.config.settings'].create({}).krafikov_nowpayments_api_key, 'key')
        for user in (self.clerk, self.payer):
            with self.assertRaises(AccessError):
                self.env['ir.config_parameter'].with_user(user).search([('key', '=like', 'krafikov_nowpayments.%')])
        view = self.env['res.config.settings'].get_view(self.env.ref('base.res_config_settings_view_form').id)
        self.assertIn('krafikov_nowpayments_setup', view['arch'])

    def test_connection_test(self):
        server = self.live()
        action = self.env['res.config.settings'].create({}).action_krafikov_test_nowpayments()
        self.assertIn('USDTTRC20', action['params']['message'])
        self.assertEqual(server.paths(), ['/auth'], "No payout")
        server.answers['POST', '/auth'] = (403, {'message': "Wrong password"})
        with self.assertRaises(UserError):
            self.env['res.config.settings'].create({}).action_krafikov_test_nowpayments()
