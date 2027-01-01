from unittest.mock import patch

from odoo import SUPERUSER_ID, Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user, tagged

from .common import BillCheckCommon


@tagged('post_install', '-at_install')
class TestApproval(BillCheckCommon):

    def assertBlocked(self, function, *args, **kwargs):
        with self.assertRaises((UserError, AccessError)), self.cr.savepoint():
            function(*args, **kwargs)

    def test_approve_then_post(self):
        bill = self.read_bill()
        self.assertTrue(bill.with_user(self.approver).hide_post_button)
        self.approve(bill)
        self.assertRecordValues(bill.sudo(), [{
            'krafikov_approval_state': 'approved', 'krafikov_approved_by_id': self.approver.id, 'state': 'draft',
        }])
        self.assertFalse(bill.sudo().activity_ids)
        bill.invalidate_recordset()
        self.assertFalse(bill.with_user(self.approver).hide_post_button)
        bill.with_user(self.clerk).action_post()
        self.assertEqual((bill.state, bill.sudo().krafikov_approval_state), ('posted', 'approved'))

    def test_every_route_to_posting_is_closed(self):
        bill = self.read_bill()
        for user in (self.clerk, self.approver, self.env['res.users'].browse(SUPERUSER_ID)):
            move = bill.with_user(user)
            self.assertBlocked(move.action_post)
            self.assertBlocked(move._post)
            self.assertBlocked(move._post, soft=False)
            self.assertBlocked(move.write, {'state': 'posted'})
            self.assertBlocked(move.with_context(krafikov_skip_refresh=True, krafikov_bill_check_posting=True).action_post)
        wizard = self.env['validate.account.move'].with_context(
            active_model='account.move', active_ids=bill.ids,
        ).create({})
        self.assertBlocked(wizard.validate_move)
        other = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.vendor.id, 'invoice_date': self.today,
            'invoice_line_ids': [Command.create({'name': "x", 'price_unit': 1})],
        })
        self.assertBlocked((bill.sudo() | other).action_post)
        self.assertEqual(bill.state, 'draft')

    def test_posting_cannot_hide_a_change(self):
        bill = self.read_bill()
        self.approve(bill)
        for values in ({'ref': 'Other'}, {'partner_bank_id': False}):
            with self.cr.savepoint() as savepoint:
                self.assertBlocked(bill.with_user(self.clerk).write, {'state': 'posted', **values})
                savepoint.rollback()

    def test_scheduled_posting_is_closed(self):
        bill = self.read_bill()
        bill.sudo().write({'auto_post': 'monthly', 'date': self.today})
        ordinary = self.posted_bill()
        ordinary.button_draft()
        ordinary.auto_post = 'at_date'
        with patch.object(self.registry['ir.cron'], '_commit_progress'), \
                patch.object(self.registry['ir.cron'], '_rollback_progress'):
            self.env['account.move']._autopost_draft_entries()
            self.assertEqual((bill.state, bill.auto_post), ('draft', 'monthly'), "It keeps waiting")
            self.assertEqual(ordinary.state, 'posted')
            self.approve(bill)
            self.env['account.move']._autopost_draft_entries()
        self.assertEqual(bill.state, 'posted')
        following = self.env['account.move'].search([('auto_post_origin_id', '=', bill.id), ('id', '!=', bill.id)])
        self.assertEqual(following.krafikov_approval_state, 'to_approve')

    def test_automatic_posting_by_vendor_is_closed(self):
        bill = self.read_bill()
        self.company.autopost_bills = True
        self.vendor.autopost_bills = 'always'
        bill.sudo()._autopost_bill()
        self.assertEqual(bill.state, 'draft')

    def test_approval_fields_cannot_be_forged(self):
        bill = self.read_bill()
        for user in (self.clerk, self.approver):
            move = bill.with_user(user)
            for values in (
                {'krafikov_approval_state': 'approved'}, {'krafikov_approval_state': False}, {'krafikov_check_id': False},
                {'krafikov_approval_fingerprint': 'x'}, {'krafikov_approved_by_id': user.id},
            ):
                self.assertBlocked(move.write, values)
            self.assertBlocked(
                move.with_context(default_krafikov_approval_state='approved').create, {'move_type': 'in_invoice'},
            )
            self.assertBlocked(move.create, {'move_type': 'in_invoice', 'krafikov_approval_state': 'approved'})
            run = bill.sudo().krafikov_check_id.with_user(user)
            self.assertBlocked(run.write, {'state': 'done'})
            self.assertBlocked(run.unlink)

    def test_only_an_approver_can_approve(self):
        bill = self.read_bill()
        self.assertBlocked(self.approve, bill, self.clerk)
        self.assertBlocked(self.approve, bill, self.env['res.users'].browse(SUPERUSER_ID))
        self.assertBlocked(self.approve, bill.sudo(), self.clerk)

    def test_a_bill_changed_in_the_meantime(self):
        bill = self.read_bill()
        move = bill.with_user(self.approver)
        seen = move.krafikov_fingerprint
        bill.ref = 'INV-999'
        self.assertBlocked(move.with_context(krafikov_seen_fingerprint=seen).action_krafikov_approve)
        self.assertBlocked(move.action_krafikov_approve)

    def test_changes_after_the_approval(self):
        product = self.product_a
        changes = [
            {'ref': 'X'}, {'partner_id': self.partner_a.id}, {'invoice_date_due': self.today, 'invoice_payment_term_id': False},
            {'payment_reference': 'X'}, {'partner_bank_id': False},
        ]
        for field, value in (
            ('price_unit', 51), ('quantity', 5), ('discount', 1), ('tax_ids', [Command.clear()]), ('name', "X"),
            ('product_id', product.id), ('account_id', self.company_data['default_account_assets'].id),
        ):
            changes.append((field, value))
        for index, change in enumerate(changes):
            with self.subTest(change):
                bill = self.read_bill(content=self.make_pdf(str(index)), invoice_number=f'N-{index}')
                self.approve(bill)
                if isinstance(change, tuple):
                    bill.invoice_line_ids[0].write({change[0]: change[1]})
                else:
                    bill.write(change)
                self.env.flush_all()
                self.assertBlocked(bill.action_post)
                bill.invalidate_recordset()
                self.assertTrue(
                    bill.krafikov_approval_outdated or bill.krafikov_approval_state == 'to_approve',
                )

    def test_form_change_revokes_the_approval(self):
        bill = self.read_bill()
        self.approve(bill)
        with Form(bill.with_user(self.clerk)) as form, form.invoice_line_ids.edit(0) as line:
            line.price_unit = 60
        self.assertEqual(bill.krafikov_approval_state, 'to_approve')
        self.assertIn('TOTAL_MISMATCH', self.codes(bill))
        self.assertTrue(bill.sudo().activity_ids)

    def test_harmless_changes_keep_the_approval(self):
        bill = self.read_bill()
        self.approve(bill)
        bill.write({'narration': "<p>note</p>"})
        bill.message_post(body="Hello")
        bill.action_post()
        self.assertEqual(bill.state, 'posted')

    def test_reset_to_draft_ends_the_approval(self):
        bill = self.read_bill()
        self.approve(bill)
        bill.action_post()
        bill.button_draft()
        self.assertEqual(bill.krafikov_approval_state, 'to_approve')
        self.assertBlocked(bill.action_post)

    def test_blocking_anomaly(self):
        bill = self.read_bill(total='400.00')
        self.assertBlocked(self.approve, bill)
        anomaly = self.anomalies(bill)
        self.assertBlocked(anomaly.with_user(self.clerk)._override, "ok")
        self.assertBlocked(anomaly.with_user(self.approver)._override, "  ")
        wizard = self.env['krafikov.bill.reason'].with_user(self.approver).create({
            'anomaly_id': anomaly.id, 'reason': "Rounding agreed by phone",
        })
        wizard.action_confirm()
        self.assertRecordValues(anomaly, [{
            'state': 'overridden', 'reason': "Rounding agreed by phone", 'resolved_by_id': self.approver.id,
        }])
        self.assertFalse(bill.krafikov_severity)
        self.approve(bill)
        bill.action_post()
        self.assertEqual(bill.state, 'posted')

    def test_number_of_anomalies_for_other_modules(self):
        self.assertEqual(self.posted_bill()._krafikov_count_anomalies(), {'open': 0, 'accepted': 0})
        bill = self.read_bill(total='999.00', vendor_vat='BE0000000000')
        run = bill.sudo().krafikov_check_id
        self.env['krafikov.bill.anomaly'].sudo()._create_finding(
            run, {'code': 'DUPLICATE', 'severity': 'info', 'message': "Only information"},
        )
        self.assertEqual(bill.with_user(self.clerk)._krafikov_count_anomalies(), {'open': 2, 'accepted': 0})
        bill._krafikov_get_blocking_anomalies().with_user(self.approver)._override("Called")
        self.assertEqual(bill._krafikov_count_anomalies(), {'open': 1, 'accepted': 1})

    def test_new_anomaly_at_the_moment_of_approval(self):
        bill = self.read_bill()
        self.posted_bill(ref='INV-100', invoice_date=bill.invoice_date)
        self.assertEqual(self.codes(bill), [])
        result = self.approve(bill)
        self.assertEqual(result['tag'], 'display_notification')
        self.assertEqual(bill.krafikov_approval_state, 'to_approve')
        self.assertEqual(self.codes(bill), ['DUPLICATE'])

    def test_separate_approver(self):
        self.company.krafikov_bill_separate_approver = True
        second = new_test_user(
            self.env, 'second', 'krafikov_account_bill_check.group_bill_approver', company_id=self.company.id,
        )
        bill = self.read_bill(user=self.approver, total='400.00')
        self.assertEqual(bill.sudo().activity_ids.user_id, self.env['res.company']._krafikov_get_bill_approver.__func__(
            self.company, self.approver,
        ))
        self.assertBlocked(self.approve, bill, self.approver)
        self.assertBlocked(self.anomalies(bill).with_user(self.approver)._override, "ok")
        self.anomalies(bill).with_user(second)._override("ok")
        self.approve(bill, second)

    def test_reject_and_ask_again(self):
        bill = self.read_bill()
        move = bill.with_user(self.approver)
        action = move.action_krafikov_reject()
        wizard = self.env['krafikov.bill.reason'].with_user(self.approver).with_context(action['context'])
        wizard.create({'reason': "Not ordered"}).action_confirm()
        self.assertEqual(bill.krafikov_approval_state, 'rejected')
        self.assertFalse(bill.sudo().activity_ids)
        self.assertBlocked(bill.action_post)
        bill.with_user(self.clerk).action_krafikov_request_approval()
        self.assertEqual(bill.krafikov_approval_state, 'to_approve')
        self.assertEqual(len(bill.sudo().activity_ids), 1)

    def test_copy_needs_its_own_approval(self):
        bill = self.read_bill()
        self.approve(bill)
        copy = bill.copy()
        self.assertEqual(copy.krafikov_approval_state, 'to_approve')
        copy.invoice_date = self.today
        self.assertBlocked(copy.action_post)

    def test_reversal_needs_its_own_approval(self):
        bill = self.read_bill()
        self.approve(bill)
        bill.action_post()
        credit_note = bill._reverse_moves([{'invoice_date': self.today}])
        self.assertEqual((credit_note.move_type, credit_note.krafikov_approval_state), ('in_refund', 'to_approve'))
        self.assertBlocked(credit_note.action_post)

    def test_ordinary_bills_are_not_affected(self):
        bill = self.posted_bill()
        self.assertEqual(bill.state, 'posted')
        self.assertFalse(bill.krafikov_approval_state)
        self.assertFalse(bill.krafikov_panel)
        bill.button_draft()
        bill.action_post()
        self.assertEqual(bill.state, 'posted')

    def test_cancel(self):
        bill = self.read_bill()
        bill.button_cancel()
        self.assertEqual(bill.state, 'cancel')
        self.assertFalse(bill.sudo().activity_ids)
