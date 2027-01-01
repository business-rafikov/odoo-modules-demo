from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged

from odoo.addons.krafikov_ai_model_connector.providers import AIBudgetError

from .common import BillAgentCommon


@tagged('post_install', '-at_install')
class TestAgentBudget(BillAgentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.partner_id.tz = 'UTC'
        cls.company.write({'krafikov_ai_hour_budget': 100, 'krafikov_ai_day_budget': 0, 'krafikov_ai_month_budget': 0})
        cls.env['krafikov.ai.usage'].search([]).unlink()

    def setUp(self):
        super().setUp()
        steps = self.steps()
        steps[0]['input_tokens'] = 100
        self.script(steps)

    def _upload(self, count):
        bills = self.env['account.move']
        for number in range(count):
            bills += self.upload(content=self.make_pdf(f'Invoice {number}'))
        return bills.sudo().krafikov_check_id.sorted('id')

    def _notices(self):
        return self.env['mail.message'].search([('subject', '=like', 'AI budget used up%')])

    def test_documents_wait_and_continue(self):
        with freeze_time('2027-03-31 10:15:00'):
            checks = self._upload(3)
            self.process()
            self.assertEqual(checks.mapped('state'), ['done', 'queued', 'queued'])
            waiting = checks[1:]
            self.assertEqual(set(waiting.mapped('next_attempt')), {fields.Datetime.to_datetime('2027-03-31 11:00:00')})
            self.assertEqual(waiting.mapped('attempts'), [0, 0], "Waiting is not a failed attempt")
            self.assertIn('budget', waiting[0].note)
            self.assertIn('(UTC)', waiting[0].note)
            self.assertFalse(waiting.move_id.invoice_line_ids)
            self.assertEqual(waiting.move_id.mapped('krafikov_approval_state'), ['to_approve'] * 2)
            self.assertEqual(len(self._notices()), 1)
        with freeze_time('2027-03-31 11:00:01'):
            self.process()
            self.assertEqual(checks.mapped('state'), ['done', 'done', 'queued'])
            self.assertFalse(checks[1].note)
            self.assertEqual(len(self._notices()), 1, "Not every hour")

    def test_higher_budget_takes_effect_at_once(self):
        checks = self._upload(2)
        self.process()
        self.assertEqual(checks.mapped('state'), ['done', 'queued'])
        self.company.krafikov_ai_hour_budget = 0
        self.assertFalse(checks[1].next_attempt or checks[1].note)
        self.process()
        self.assertEqual(checks.mapped('state'), ['done', 'done'])

    def test_paid_answer_is_applied_without_a_budget(self):
        checks = self._upload(2)
        checks[1].proposal = {**self.proposal(), 'vendor_id': self.vendor.id}
        self.process()
        self.assertEqual(checks.mapped('state'), ['done', 'done'])

    def test_budget_used_by_another_task_meanwhile(self):
        check = self._upload(1)
        error = AIBudgetError("used up", 'hour', fields.Datetime.to_datetime('2099-01-01'))
        with patch.object(self.registry['krafikov.ai.connection'], '_run_agent', side_effect=error):
            self.process()
        self.assertEqual((check.state, check.attempts, check.waiting_for_budget), ('queued', 0, True))
