import json
from dataclasses import replace

from psycopg2 import IntegrityError

from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from odoo.addons.krafikov_ai_model_connector.providers import (
    AgentReport,
    AIResponseError,
    AITemporaryError,
    Limits,
    Message,
    Tool,
)

TOOLS = [Tool('look', "Look", {'type': 'object'}), Tool('finish', "Finish", {'type': 'object'})]


@tagged('post_install', '-at_install')
class TestAgent(TransactionCase):

    def _run(self, *steps, **limits):
        connection = self.env['krafikov.ai.connection'].create({
            'name': "Script",
            'provider': 'scripted',
            'script': json.dumps({'*': steps}),
        })
        self.calls = []
        self.report = AgentReport()

        def call_tool(name, arguments):
            self.calls.append((name, arguments))
            return 'ok', False, name == 'finish'

        return connection._run_agent(
            'system', Message(role='user', text='go'), TOOLS, call_tool, replace(Limits(), **limits), self.report,
        )

    @staticmethod
    def _call(name, arguments=None):
        return {'tool_calls': [{'name': name, 'arguments': {} if arguments is None else arguments}]}

    def test_runs_until_finished(self):
        report = self._run(self._call('look', {'a': 1}), self._call('finish'))
        self.assertEqual(self.calls, [('look', {'a': 1}), ('finish', {})])
        self.assertEqual(report.turns, 2)
        self.assertEqual([call['tool'] for call in report.calls], ['look', 'finish'])

    def test_invalid_calls_are_reported_to_the_model(self):
        report = self._run(self._call('delete_everything'), self._call('look', 'text'), self._call('finish'))
        self.assertEqual(self.calls, [('finish', {})])
        self.assertEqual([call['error'] for call in report.calls], [True, True, False])

    def test_values_that_the_database_refuses(self):
        report = self._run(self._call('look', {'a\x00': ['\x00b\ud800', float('nan'), 1]}), self._call('finish'))
        self.assertEqual(self.calls[0], ('look', {'a': ['b?', 'nan', 1]}))
        self.assertEqual(report.calls[0]['arguments'], self.calls[0][1])

    def test_one_reminder(self):
        self._run({'text': 'thinking'}, self._call('finish'))
        with self.assertRaisesRegex(AIResponseError, "without a result"):
            self._run({'text': 'thinking'}, {'text': 'still thinking'})

    def test_limits(self):
        with self.assertRaisesRegex(AIResponseError, "2 turns"):
            self._run(*[self._call('look')] * 3, max_turns=2)
        self.assertEqual(self.report.turns, 2)
        with self.assertRaises(AITemporaryError):
            self._run(self._call('finish'), time_limit=0)
        with self.assertRaisesRegex(AIResponseError, "tokens"):
            self._run(self._call('finish'), max_tokens=0)

    def test_limits_come_from_the_settings(self):
        self.env['res.config.settings'].create({
            'krafikov_ai_max_turns': 4,
            'krafikov_ai_max_pages': 9,
            'krafikov_ai_timeout': 33,
        }).execute()
        limits = self.env.company._krafikov_get_ai_limits()
        self.assertEqual((limits.max_turns, limits.max_pages, limits.max_tokens), (4, 9, Limits.max_tokens))
        connection = self.env.company.krafikov_ai_connection_id
        self.assertEqual(connection._get_provider(limits).config['timeout'], 33)
        self.assertEqual(connection._get_provider(limits).config['max_pages'], 9)

    @mute_logger('odoo.sql_db')
    def test_limits_must_be_positive(self):
        with self.assertRaises(IntegrityError):
            self.env.company.krafikov_ai_max_turns = 0
            self.env.flush_all()
