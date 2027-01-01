from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tools import file_open, mute_logger

from .common import GROUP, PayoutCommon


@tagged('post_install', '-at_install')
class TestPayoutFlow(PayoutCommon):

    def ready(self, **values):
        payout = self.prepare(self.next_bill(**values))
        self.accept(payout)
        return payout

    def test_simulation_uses_no_network(self):
        bill = self.next_bill()
        payout = self.pay(bill)
        self.assertTrue(payout.simulated)
        self.assertEqual(bill.payment_state, 'not_paid')
        self.assertFalse(payout.payment_id)

    def test_live_payment(self):
        server = self.live()
        bill = self.next_bill()
        payout = self.ready_for(bill)
        self.assertEqual(payout.coin_amount, 100)
        self.approve_payout(payout)
        self.assertEqual((payout.state, payout.batch_reference), ('code', '5000'))
        self.confirm(payout)
        self.assertEqual(payout.state, 'processing')
        self.refresh()
        self.assertEqual(bill.payment_state, 'not_paid')
        server.set_status('FINISHED', hash='0xhash', fee='1.4')
        self.refresh()
        self.assertEqual((payout.state, payout.transaction_hash, payout.fee), ('finished', '0xhash', '1.4'))
        self.assertIn(bill.payment_state, ('paid', 'in_payment'))
        self.assertEqual(payout.payment_id.journal_id, self.journal)
        self.assertEqual(payout.payment_id.amount, 100)
        self.assertEqual(server.paths().count('/payout'), 1)
        self.assertEqual((payout.prepared_by_id, payout.approved_by_id), (self.clerk, self.payer))

    def ready_for(self, bill):
        payout = self.prepare(bill)
        self.accept(payout)
        return payout

    def test_partly_paid_bill(self):
        self.live()
        bill = self.next_bill()
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=bill.ids).create({
            'journal_id': self.journal.id, 'amount': 40, 'payment_difference_handling': 'open',
        })._create_payments()
        payout = self.prepare(bill)
        self.assertEqual(payout.bill_amount, 60)

    def test_rights(self):
        bill = self.next_bill()
        payout = self.prepare(bill)
        self.accept(payout)
        for user in (self.clerk, self.approver):
            with self.assertRaises(AccessError):
                self.approve_payout(payout, user)
        with self.assertRaises(AccessError):
            self.approve_payout(payout, self.env.ref('base.user_root'))
        for values in ({'address': 'x'}, {'state': 'finished'}, {'coin_amount': 1}):
            with self.assertRaises(AccessError):
                payout.with_user(self.payer).write(values)
        with self.assertRaises(AccessError):
            self.Payout.with_user(self.payer).create({'move_id': bill.id})
        with self.assertRaises(UserError):
            payout.unlink()

    def test_separate_approver(self):
        payout = self.prepare(self.next_bill(), user=self.payer)
        self.assertNotEqual(payout.activity_ids.user_id, self.payer)
        with self.assertRaisesRegex(UserError, "Another person"):
            self.approve_payout(payout)
        self.company.krafikov_payout_separate_approver = False
        self.accept(payout)
        self.approve_payout(payout)
        self.assertEqual(payout.state, 'code')

    def test_other_company(self):
        payout = self.prepare(self.next_bill())
        company = self.company_data_2['company'] if hasattr(self, 'company_data_2') else self.env['res.company'].create({'name': "Other"})
        stranger = new_test_user(self.env, 'stranger', GROUP, company_id=company.id)
        with self.assertRaises(AccessError):
            self.approve_payout(payout, stranger)

    def test_wallet_must_be_verified_and_fit(self):
        bill = self.next_bill()
        with self.assertRaisesRegex(UserError, "verified"):
            self.prepare(bill, wallet=self.make_wallet('unverified', verified=False))
        with self.assertRaisesRegex(UserError, "belong"):
            self.prepare(bill, wallet=self.make_wallet('a', partner=self.partner_a))
        with self.assertRaisesRegex(UserError, "networks"):
            self.prepare(bill, coin=self.env.ref('krafikov_account_bill_agent_nowpayments.stablecoin_usdt_ethereum'))

    def test_wallet_archived_before_approval(self):
        payout = self.ready()
        self.wallet.active = False
        with self.assertRaisesRegex(UserError, "verified"):
            self.approve_payout(payout)

    def test_one_open_payout(self):
        bill = self.next_bill()
        payout = self.prepare(bill)
        with self.assertRaisesRegex(UserError, "not finished"):
            self.prepare(bill)
        payout.with_user(self.clerk).action_cancel()
        self.prepare(bill)

    def test_unseen_change(self):
        payout = self.ready().with_user(self.payer)
        with self.assertRaisesRegex(UserError, "changed since"):
            payout.action_approve()
        seen = payout.fingerprint
        payout.sudo().coin_amount = 101
        with self.assertRaisesRegex(UserError, "changed since"):
            payout.with_context(krafikov_seen_fingerprint=seen).action_approve()

    def test_old_quote(self):
        payout = self.ready()
        payout.sudo().quoted_on = fields.Datetime.now() - timedelta(minutes=31)
        with self.assertRaisesRegex(UserError, "too old"):
            self.approve_payout(payout)
        payout.with_user(self.clerk).action_refresh_quote()
        self.approve_payout(payout)
        self.assertEqual(payout.state, 'code')

    def test_limits(self):
        self.company.krafikov_payout_limit = 99
        payout = self.ready()
        with self.assertRaisesRegex(UserError, "per payout"):
            self.approve_payout(payout)
        self.company.krafikov_payout_limit = 0
        self.company.krafikov_payout_day_limit = 150
        self.approve_payout(payout)
        second = self.ready(amount=60)
        with self.assertRaisesRegex(UserError, "24 hours"):
            self.approve_payout(second)
        with self.assertRaises(ValidationError):
            self.company.krafikov_payout_day_limit = -1

    def test_refused_request(self):
        server = self.live()
        payout = self.ready()
        server.answers['POST', '/payout'] = (400, {'message': "Your IP is not whitelisted"})
        self.approve_payout(payout)
        self.assertEqual(payout.state, 'to_approve')
        self.assertIn("whitelisted", payout.note)
        server.answers.clear()
        self.approve_payout(payout)
        self.assertEqual(payout.state, 'code')

    def test_low_balance(self):
        server = self.live()
        payout = self.ready()
        server.balance = {}
        with self.assertRaisesRegex(UserError, "balance"):
            self.approve_payout(payout)
        self.assertNotIn('/payout', server.paths())

    def test_lost_answer_is_found(self):
        """The request arrived, but the answer got lost."""
        server = self.live()
        payout = self.ready()
        original = server.answer

        def lose(method, path, query, body):
            result = original(method, path, query, body)
            return (200, 'drop') if (method, path) == ('POST', '/payout') else result
        server.answer = lose
        self.approve_payout(payout)
        self.assertEqual(payout.state, 'unknown')
        with self.assertRaises(UserError):
            self.prepare(payout.move_id)
        with self.assertRaisesRegex(UserError, "under way"):
            payout.move_id.button_draft()
        self.refresh()
        self.assertEqual((payout.state, payout.batch_reference), ('code', '5000'))
        self.assertEqual(server.paths().count('/payout'), 1)

    def test_lost_request(self):
        """The request never arrived. Only an approver can say so, after all requests have expired."""
        server = self.live()
        payout = self.ready()
        server.answers['POST', '/payout'] = (502, {})
        self.approve_payout(payout)
        self.refresh()
        self.assertEqual(payout.state, 'unknown')
        with self.assertRaises(AccessError):
            payout.with_user(self.clerk).action_cancel()
        with self.assertRaisesRegex(UserError, "Wait"):
            payout.with_user(self.payer).action_cancel()
        payout.sudo().requested_on = fields.Datetime.now() - timedelta(hours=3)
        payout.with_user(self.payer).action_cancel()
        self.assertEqual(payout.state, 'cancelled')
        self.assertEqual(server.paths().count('/payout'), 1)

    def test_server_stopped_during_request(self):
        self.live()
        payout = self.ready()
        payout.sudo().write({'state': 'sending', 'requested_on': fields.Datetime.now()})
        self.refresh()
        self.assertEqual(payout.state, 'sending')
        payout.sudo().requested_on = fields.Datetime.now() - timedelta(minutes=11)
        self.refresh()
        self.assertEqual(payout.state, 'unknown')

    def test_other_address_in_the_answer(self):
        for echo in ({'address': 'Tother'}, {'amount': '1000'}, {'currency': 'btc'}, {'extra_id': '5'}):
            with self.subTest(echo=echo):
                server = self.live()
                server.echo = echo
                payout = self.ready()
                self.approve_payout(payout)
                self.assertEqual(payout.state, 'unknown')
                with self.assertRaises(UserError):
                    self.confirm(payout)
                self.refresh()
                self.assertEqual(payout.state, 'unknown')
                server.set_status('REJECTED')
                self.refresh()
                self.assertEqual(payout.state, 'rejected')

    def test_code(self):
        server = self.live()
        payout = self.ready()
        self.approve_payout(payout)
        with self.assertRaises(AccessError):
            self.confirm(payout, user=self.clerk)
        with self.assertRaisesRegex(UserError, "6 digits"):
            self.confirm(payout, '12')
        for _attempt in range(5):
            self.confirm(payout, '999999')
        self.assertEqual((payout.state, payout.code_attempts), ('code', 5))
        with self.assertRaisesRegex(UserError, "Too many"):
            self.confirm(payout)
        self.assertEqual(server.paths().count('/payout/5000/verify'), 5)
        server.set_status('REJECTED')
        self.refresh()
        self.assertEqual(payout.state, 'rejected')
        self.prepare(payout.move_id)

    def test_last_check_before_the_code(self):
        """A duplicate that was paid between the approval and the code stops the payout."""
        server = self.live()
        payout = self.ready()
        self.approve_payout(payout)
        other = self.next_bill(amount=80, invoice_number=payout.move_id.ref)
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=other.ids).create({
            'journal_id': self.journal.id,
        })._create_payments()
        self.assertEqual(self.confirm(payout)['tag'], 'display_notification')
        self.assertEqual(self.blocking(payout), ['DUPLICATE_PAID'])
        self.assertNotIn('/payout/5000/verify', server.paths())
        self.accept(payout)
        self.confirm(payout)
        self.assertEqual(payout.state, 'processing')

    def test_changed_at_nowpayments_before_the_code(self):
        server = self.live()
        payout = self.ready()
        self.approve_payout(payout)
        server.set_status('CREATING', address='Tother')
        with self.assertRaisesRegex(UserError, "another address"):
            self.confirm(payout)
        self.assertNotIn('/payout/5000/verify', server.paths())

    def test_unclear_answer_to_the_code(self):
        server = self.live()
        payout = self.ready()
        self.approve_payout(payout)
        server.answers['POST', '/payout/5000/verify'] = (500, {})
        self.confirm(payout)
        self.assertEqual(payout.state, 'processing')
        self.refresh()
        self.assertEqual(payout.state, 'code', "NOWPayments still waits")

    def test_failed_is_not_final(self):
        server = self.live()
        payout = self.ready()
        self.approve_payout(payout)
        self.confirm(payout)
        server.set_status('FAILED', error="Network")
        self.refresh()
        self.assertEqual(payout.state, 'failed')
        self.assertTrue(payout.activity_ids)
        with self.assertRaises(UserError):
            self.prepare(payout.move_id)
        with self.assertRaisesRegex(UserError, "under way"):
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=payout.move_id.ids,
            ).create({'journal_id': self.journal.id})._create_payments()
        server.set_status('FINISHED')
        self.refresh()
        self.assertEqual(payout.state, 'finished')
        self.assertTrue(payout.payment_id)

    def test_unknown_status(self):
        server = self.live()
        payout = self.ready()
        self.approve_payout(payout)
        server.set_status('NEW_WORD')
        self.refresh()
        self.assertEqual(payout.state, 'code')
        self.assertIn('new_word', payout.note)

    def test_payment_by_hand(self):
        """Without a journal, the payment is not entered, and no second payout is possible."""
        server = self.live()
        self.company.krafikov_nowpayments_journal_id = False
        bill = self.next_bill()
        payout = self.pay(bill, server)
        self.assertFalse(payout.payment_id)
        self.assertIn("by hand", payout.note)
        with self.assertRaisesRegex(UserError, "already paid"):
            self.prepare(bill)

    def test_one_broken_payout_does_not_stop_others(self):
        server = self.live()
        first, second = self.ready(), self.ready(amount=50)
        for payout in (first, second):
            self.approve_payout(payout)
            self.confirm(payout)
        server.set_status('FINISHED')
        server.answers['GET', f'/payout/{first.batch_reference}'] = (500, {})
        self.refresh()
        self.assertEqual((first.state, second.state), ('processing', 'finished'))

    def test_mode(self):
        payout = self.ready()
        self.live()
        with self.assertRaisesRegex(UserError, "simulation and live"):
            self.approve_payout(payout)
        self.company.krafikov_nowpayments_mode = 'off'
        with self.assertRaisesRegex(UserError, "switched off"):
            self.prepare(self.next_bill())

    def test_simulation_can_be_cancelled_any_time(self):
        payout = self.ready()
        self.approve_payout(payout)
        payout.with_user(self.clerk).action_cancel()
        self.assertEqual(payout.state, 'cancelled')

    @mute_logger('odoo.sql_db')
    def test_neutralize(self):
        """A copy of the database never pays."""
        self.live()
        payout = self.ready()
        self.approve_payout(payout)
        self.env.flush_all()
        with file_open('krafikov_account_bill_agent_nowpayments/data/neutralize.sql') as script:
            self.env.cr.execute(script.read())
        self.env.invalidate_all()
        self.assertEqual(self.company.krafikov_nowpayments_mode, 'simulation')
        self.assertEqual(payout.state, 'cancelled')
        self.assertFalse(self.env['ir.config_parameter'].search([('key', '=like', 'krafikov_nowpayments.%')]))
