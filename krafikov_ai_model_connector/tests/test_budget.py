import json
from datetime import datetime, timedelta

from freezegun import freeze_time
from psycopg2 import IntegrityError

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

from odoo.addons.krafikov_ai_model_connector.providers import (
    AIBudgetError,
    AIRefusalError,
    AIResponseError,
    Limits,
    Message,
    Tool,
)


@tagged('post_install', '-at_install')
class TestBudget(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({'name': "Budget company"})
        cls.company.partner_id.tz = 'UTC'
        cls.connection = cls.env['krafikov.ai.connection'].create({'name': "Script", 'provider': 'scripted'})

    def _set_budgets(self, hour=0, day=0, month=0):
        self.company.write({
            'krafikov_ai_hour_budget': hour, 'krafikov_ai_day_budget': day, 'krafikov_ai_month_budget': month,
        })

    def _run(self, *steps):
        self.connection.script = json.dumps({'*': steps})
        return self.connection._run_agent(
            'system', Message(role='user', text='go'), [Tool('finish', "Finish", {'type': 'object'})],
            lambda name, arguments: ('ok', False, True), Limits(), company=self.company,
        )

    def _use(self, tokens=100):
        return self._run({
            'tool_calls': [{'name': 'finish', 'arguments': {}}], 'input_tokens': tokens - 10, 'output_tokens': 10,
        })

    def _used(self):
        return tuple(self.company._krafikov_get_ai_usage().values())

    def test_every_period(self):
        for period, moments in {
            'hour': ('2027-03-31 10:00:00', '2027-03-31 10:59:59', '2027-03-31 11:00:00'),
            'day': ('2027-03-31 00:00:00', '2027-03-31 23:59:59', '2027-04-01 00:00:00'),
            'month': ('2027-12-01 00:00:00', '2027-12-31 23:59:59', '2028-01-01 00:00:00'),
        }.items():
            with self.subTest(period=period):
                self.env['krafikov.ai.usage'].search([]).unlink()
                self._set_budgets(**{period: 100})
                with freeze_time(moments[0]):
                    self._use(99)
                    self._use(1000)
                with freeze_time(moments[1]), self.assertRaises(AIBudgetError) as caught:
                    self._use()
                self.assertEqual(caught.exception.period, period)
                self.assertEqual(caught.exception.retry_at, datetime.fromisoformat(moments[2]))
                with freeze_time(moments[2]):
                    self._use()

    def test_time_zone_of_the_company(self):
        self.company.partner_id.tz = 'Asia/Kolkata'
        with freeze_time('2027-03-31 20:10:00'):
            # 01:40 on 1 April in India, which is 5.5 hours ahead.
            self.assertEqual({
                period: tuple(moment.isoformat(' ', 'minutes') for moment in moments)
                for period, moments in self.company._krafikov_get_ai_periods().items()
            }, {
                'hour': ('2027-03-31 19:30', '2027-03-31 20:30'),
                'day': ('2027-03-31 18:30', '2027-04-01 18:30'),
                'month': ('2027-03-31 18:30', '2027-04-30 18:30'),
            })
        self.company.partner_id.tz = 'Europe/Lisbon'
        with freeze_time('2027-03-28 12:00:00'):
            begin, end = self.company._krafikov_get_ai_periods()['day']
            self.assertEqual(end - begin, timedelta(hours=23), "The clocks change on this day")

    @freeze_time('2027-03-31 10:30:00')
    def test_longest_wait_counts(self):
        self._set_budgets(hour=100, day=100, month=5000)
        self._use()
        with self.assertRaises(AIBudgetError) as caught:
            self._use()
        self.assertEqual(caught.exception.period, 'day')

    def test_zero_means_no_limit(self):
        self._set_budgets()
        self._use(2_000_000_000)
        self._use(2_000_000_000)
        self.assertEqual(self._used(), (4_000_000_000,) * 3)

    def test_failed_tasks_and_single_questions_count(self):
        self._set_budgets(hour=150)
        # Not assertRaises, which would also undo what was recorded.
        try:
            self._run({'text': 'thinking', 'input_tokens': 100})
        except AIResponseError as error:
            failure = str(error)
        self.assertIn("no answer", failure)
        self.assertEqual(self._used(), (100, 100, 100))
        question = [Message(role='user', text='hello')]
        self.connection._complete('system', question, company=self.company)
        self.assertEqual(self._used(), (200, 200, 200))
        with self.assertRaises(AIBudgetError):
            self.connection._complete('system', question, company=self.company)

    def test_useless_answers_count(self):
        refusal = {'error': 'refusal', 'input_tokens': 90, 'output_tokens': 10}
        for ask in (
            lambda: self._run(refusal),
            lambda: self.connection._complete('system', [Message(role='user', text='hi')], company=self.company),
        ):
            try:
                ask()
            except AIRefusalError as error:
                failure = error
            self.assertEqual(failure.input_tokens, 90)
        self.assertEqual(self._used(), (200, 200, 200))

    def test_companies_are_separate(self):
        self._set_budgets(hour=100)
        self._use()
        self.env['res.company'].create({'name': "Other"})._krafikov_check_ai_budget()

    def test_settings(self):
        self._use()
        settings = self.env['res.config.settings'].with_company(self.company).create({'krafikov_ai_day_budget': 70})
        self.assertEqual(settings.krafikov_ai_month_used, 100)
        settings.execute()
        self.assertEqual(self.company.krafikov_ai_day_budget, 70)

    def test_old_usage_is_deleted(self):
        with freeze_time('2025-01-01'):
            self._use()
        self._use()
        self.env['krafikov.ai.usage']._gc_old_usage()
        self.assertEqual(self.env['krafikov.ai.usage'].search_count([('company_id', '=', self.company.id)]), 1)

    def test_only_administrators_see_usage(self):
        user = new_test_user(self.env, 'ai_usage_user', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.env['krafikov.ai.usage'].with_user(user).search([])

    @mute_logger('odoo.sql_db')
    def test_budgets_must_not_be_negative(self):
        with self.assertRaises(IntegrityError):
            self._set_budgets(hour=-1)
            self.env.flush_all()
