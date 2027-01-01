import os
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import file_open

from odoo.addons.krafikov_ai_model_connector.providers import (
    AIConfigurationError,
    AnthropicProvider,
    Message,
)


@tagged('post_install', '-at_install')
class TestConnection(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.haiku = cls.env.ref('krafikov_ai_model_connector.connection_claude_haiku')
        cls.user = new_test_user(cls.env, 'ai_connector_user', groups='base.group_user')

    def test_haiku_is_the_default(self):
        self.assertRecordValues(self.haiku, [{'provider': 'anthropic', 'model': 'claude-haiku-5-5'}])
        company = self.env['res.company'].create({'name': "New company"})
        self.assertEqual(company.krafikov_ai_connection_id, self.haiku)

    def test_only_administrators_have_access(self):
        with self.assertRaises(AccessError):
            self.haiku.with_user(self.user).read(['name'])
        with self.assertRaises(AccessError):
            self.env.company.with_user(self.user).read(['krafikov_ai_connection_id'])

    def test_key_is_a_system_parameter(self):
        self.haiku.api_key = ' secret-key '
        parameter = f'krafikov_ai_model_connector.api_key.{self.haiku.id}'
        self.assertEqual(self.env['ir.config_parameter'].get_str(parameter), 'secret-key')
        self.haiku.invalidate_recordset()
        self.assertEqual(self.haiku.api_key, 'secret-key')
        self.assertEqual(self.haiku._get_provider().config['api_key'], 'secret-key')
        self.assertNotIn('api_key', self.haiku._get_provider_class().__dict__)

    def test_key_is_deleted_with_the_connection(self):
        connection = self.haiku.copy()
        connection.api_key = 'other-key'
        parameter = connection._api_key_parameter()
        connection.unlink()
        self.assertFalse(self.env['ir.config_parameter'].search([('key', '=', parameter)]))

    def test_key_from_the_environment(self):
        with patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'from-environment'}):
            self.assertEqual(self.haiku._get_provider().config['api_key'], 'from-environment')
            self.haiku.api_key = 'stored'
            self.assertEqual(self.haiku._get_provider().config['api_key'], 'stored')

    def test_other_environment_variables_cannot_be_read(self):
        for name in ('PGPASSWORD', 'HOME', 'my_API_KEY', 'X_API_KEY_OLD'):
            with self.assertRaises(ValidationError):
                self.haiku.api_key_variable = name

    def test_invalid_addresses(self):
        for url in ('ftp://example.com', 'example.com', 'http://user:password@example.com', 'file:///etc/passwd'):
            with self.assertRaises(ValidationError):
                self.haiku.base_url = url
        with self.assertRaises(ValidationError):
            self.env['krafikov.ai.connection'].create({'name': "No address", 'provider': 'openai_compatible', 'model': 'x'})

    def test_invalid_scripts(self):
        for script in ('{', '[]', '{"*": "text"}'):
            with self.assertRaises(ValidationError):
                self.env['krafikov.ai.connection'].create({'name': "Script", 'provider': 'scripted', 'script': script})

    def test_archived_connection_is_not_used(self):
        self.haiku.active = False
        with self.assertRaises(AIConfigurationError):
            self.haiku._complete('system', [Message(role='user', text='hello')])

    def test_neutralize(self):
        """A copy of the database sends no invoice to an AI."""
        self.haiku.api_key = 'secret'
        self.env.flush_all()
        with file_open('krafikov_ai_model_connector/data/neutralize.sql') as script:
            self.env.cr.execute(script.read())
        self.env.invalidate_all()
        self.assertFalse(self.haiku.active)
        self.assertFalse(self.env['ir.config_parameter'].search([('key', '=like', 'krafikov_ai_model_connector.api_key.%')]))

    def test_connection_test_shows_errors(self):
        self.haiku.api_key_variable = False
        with self.assertRaisesRegex(UserError, "No API key"):
            self.haiku.action_test_connection()
        with patch.object(AnthropicProvider, 'complete', side_effect=AssertionError("must not be called")), \
             self.assertRaises(AccessError):
            self.haiku.with_user(self.user).action_test_connection()
