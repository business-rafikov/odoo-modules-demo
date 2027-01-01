import json
import os
import re
import time
from urllib.parse import urlsplit

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.krafikov_ai_model_connector.providers import (
    AgentReport,
    AIConfigurationError,
    AIError,
    AnthropicProvider,
    Limits,
    Message,
    OpenAICompatibleProvider,
    ScriptedProvider,
    run_agent,
)

# Only variables that are clearly meant to hold a model key can be read, so that
# the field cannot be used to send other server secrets to a chosen address.
API_KEY_VARIABLE = re.compile(r'[A-Z][A-Z0-9_]*_API_KEY')


class KrafikovAiConnection(models.Model):
    _name = 'krafikov.ai.connection'
    _description = "AI Model Connection"
    _order = 'sequence, id'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    provider = fields.Selection(
        selection=[
            ('anthropic', "Anthropic"),
            ('openai_compatible', "OpenAI-compatible (local or external)"),
            ('scripted', "Scripted (tests and demo, no AI)"),
        ],
        required=True,
        default='anthropic',
    )
    model = fields.Char(help="Technical name of the model, for example claude-haiku-5-5.")
    base_url = fields.Char(
        string="Server Address",
        help="For example http://localhost:11434/v1 for a local Ollama server. "
             "Leave empty to use the official Anthropic service.",
    )
    api_key_variable = fields.Char(
        string="API Key Variable",
        help="Environment variable of the server that holds the API key. Its name must end with _API_KEY. "
             "Used when no key is stored in Odoo.",
    )
    api_key = fields.Char(
        string="API Key",
        compute='_compute_api_key',
        inverse='_inverse_api_key',
        help="Stored as a system parameter that only administrators can read.",
    )
    effort = fields.Selection(
        selection=[('low', "Low"), ('medium', "Medium"), ('high', "High")],
        default='medium',
        help="How much the model thinks. Higher is slower and costs more. Anthropic only.",
    )
    supports_tools = fields.Boolean(string="Tool Calls", default=True)
    supports_images = fields.Boolean(string="Reads Images", default=True)
    supports_pdf = fields.Boolean(
        string="Reads PDF",
        default=True,
        help="If disabled, the text of a PDF is sent instead, or images of its pages if it has no reliable text, for example scans and Arabic or Tamil documents.",
    )
    token_limit_parameter = fields.Selection(
        selection=[('max_tokens', "max_tokens"), ('max_completion_tokens', "max_completion_tokens")],
        required=True,
        default='max_tokens',
        help="Name of the output limit in the request. Some external services need max_completion_tokens.",
    )
    max_output_tokens = fields.Integer(required=True, default=16000)
    timeout = fields.Integer(string="Timeout (seconds)", required=True, default=60)
    script = fields.Text(
        help="JSON object: document name, or * for any document, to a list of answers that are given in order.",
    )

    _positive_limits = models.Constraint(
        'CHECK (max_output_tokens > 0 AND timeout > 0)',
        "The output limit and the timeout must be positive.",
    )

    def _api_key_parameter(self):
        self.ensure_one()
        return f'krafikov_ai_model_connector.api_key.{self.id}'

    def _compute_api_key(self):
        parameters = self.env['ir.config_parameter']
        for connection in self:
            connection.api_key = connection._origin and parameters.get_str(connection._origin._api_key_parameter())

    def _inverse_api_key(self):
        parameters = self.env['ir.config_parameter']
        for connection in self:
            parameters.set_str(connection._api_key_parameter(), (connection.api_key or '').strip())

    def unlink(self):
        keys = [connection._api_key_parameter() for connection in self]
        result = super().unlink()
        self.env['ir.config_parameter'].search([('key', 'in', keys)]).unlink()
        return result

    @api.constrains('provider', 'model', 'base_url')
    def _check_address(self):
        for connection in self:
            if connection.provider != 'scripted' and not (connection.model or '').strip():
                raise ValidationError(self.env._("Enter the technical name of the model."))
            if connection.provider == 'openai_compatible' and not connection.base_url:
                raise ValidationError(self.env._("An OpenAI-compatible connection needs a server address."))
            if connection.base_url:
                try:
                    url = urlsplit(connection.base_url)
                    valid = url.scheme in ('http', 'https') and url.hostname and not (url.username or url.password)
                except ValueError:
                    valid = False
                if not valid:
                    raise ValidationError(self.env._(
                        "The server address must start with http:// or https:// and must not contain a password.",
                    ))

    @api.constrains('api_key_variable')
    def _check_api_key_variable(self):
        for connection in self:
            if connection.api_key_variable and not API_KEY_VARIABLE.fullmatch(connection.api_key_variable):
                raise ValidationError(self.env._("The name of the API key variable must be in capitals and end with _API_KEY."))

    @api.constrains('provider', 'script')
    def _check_script(self):
        for connection in self.filtered(lambda c: c.provider == 'scripted'):
            try:
                script = json.loads(connection.script or '{}')
            except ValueError as error:
                raise ValidationError(self.env._("The script is not valid JSON: %s", error)) from error
            if not isinstance(script, dict) or not all(isinstance(steps, list) for steps in script.values()):
                raise ValidationError(self.env._("The script must map document names to lists of answers."))

    def _get_provider_class(self):
        """Hook: return the class that talks to ``self.provider``."""
        self.ensure_one()
        return {
            'anthropic': AnthropicProvider,
            'openai_compatible': OpenAICompatibleProvider,
            'scripted': ScriptedProvider,
        }[self.provider]

    def _get_provider(self, limits=None):
        self.ensure_one()
        connection = self.sudo()
        limits = limits or Limits()
        if not connection.active:
            raise AIConfigurationError(self.env._("The AI connection %s is archived.", connection.name))
        return connection._get_provider_class()({
            'model': connection.model,
            'base_url': connection.base_url,
            'api_key': connection.api_key or os.environ.get(connection.api_key_variable or '') or None,
            'effort': connection.effort,
            'supports_tools': connection.supports_tools,
            'supports_images': connection.supports_images,
            'supports_pdf': connection.supports_pdf,
            'token_limit_parameter': connection.token_limit_parameter,
            'max_output_tokens': connection.max_output_tokens,
            'timeout': connection.timeout,
            'max_pages': limits.max_pages,
            'max_file_size': limits.max_file_size,
            'script': json.loads(connection.script or '{}') if connection.provider == 'scripted' else {},
        })

    def _record_usage(self, company, input_tokens, output_tokens):
        """Count tokens towards the budgets of a company."""
        self.ensure_one()
        if input_tokens or output_tokens:
            self.env['krafikov.ai.usage'].sudo().create({
                'company_id': company.id,
                'connection_id': self.id,
                'model': self.sudo().model or self.sudo().name,
                'input_tokens': input_tokens,
                'output_tokens': output_tokens,
            })

    def _complete(self, system, messages, tools=(), deadline=None, limits=None, company=None):
        """Ask the model for its next answer.

        :param str system: instructions for the model
        :param list[Message] messages: the conversation so far, oldest first
        :param tools: sequence of :class:`Tool` the model may call
        :param float deadline: moment on the ``time.monotonic()`` clock after which no answer is useful
        :param Limits limits: limits for documents
        :param company: company whose budgets apply, by default the current one
        :rtype: Answer
        :raise AIError: one of its subclasses, which says whether trying again can help
        """
        company = company or self.env.company
        provider = self._get_provider(limits)
        company._krafikov_check_ai_budget()
        try:
            answer = provider.complete(system, messages, tools, deadline=deadline)
        except AIError as error:
            self._record_usage(company, error.input_tokens, error.output_tokens)
            raise
        self._record_usage(company, answer.input_tokens, answer.output_tokens)
        return answer

    def _run_agent(self, system, message, tools, call_tool, limits, report=None, company=None):
        """Let the model call tools until the task is finished. See :func:`run_agent`.

        The budgets of the company are checked once, before the task begins, so that a task that was paid for in
        part is not thrown away. What was used is counted also if the task fails. A caller that rolls the
        transaction back afterwards has to call :meth:`_record_usage` again.

        :param company: company whose budgets apply, by default the current one
        """
        company = company or self.env.company
        report = report or AgentReport()
        provider = self._get_provider(limits)
        company._krafikov_check_ai_budget()
        try:
            return run_agent(provider, system, message, tools, call_tool, limits, report)
        finally:
            self._record_usage(company, report.input_tokens, report.output_tokens)

    def action_test_connection(self):
        """Send one short question. With an external provider, this is a paid call."""
        self.ensure_one()
        self.check_access('write')
        if self.provider == 'scripted':
            raise UserError(self.env._("A scripted connection has no AI model to test."))
        try:
            answer = self._complete(
                "Answer with one word.",
                [Message(role='user', text="Say OK.")],
                deadline=time.monotonic() + self.timeout,
            )
        except AIError as error:
            raise UserError(str(error)) from error
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': self.env._("The model answered"),
                'message': answer.text[:200],
            },
        }
