import base64
import io
import os
import time
from unittest.mock import Mock, patch

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from odoo.tests import BaseCase, tagged

from odoo.addons.krafikov_ai_model_connector.providers import (
    AIConfigurationError,
    AIRefusalError,
    AIResponseError,
    AITemporaryError,
    AnthropicProvider,
    Document,
    Message,
    OpenAICompatibleProvider,
    ScriptedProvider,
    Tool,
    ToolResult,
)

from .fake_server import FakeAIServer, claude_answer, claude_error, openai_answer

TOOL = Tool('lookup', "Look something up", {
    'type': 'object',
    'properties': {'name': {'type': 'string'}},
    'required': ['name'],
    'additionalProperties': False,
})
KEY = 'test-key-123'


def make_pdf(text=None, pages=1, image_format='JPEG'):
    """Return a PDF with text, or a scan: pages that only hold an image."""
    photo = io.BytesIO()
    Image.new('RGB', (200, 300), 'white').save(photo, format=image_format)
    buffer = io.BytesIO()
    with patch('reportlab.rl_config.useA85', 0):
        canvas = Canvas(buffer)
        for _page in range(pages):
            if text:
                canvas.drawString(50, 700, text)
            else:
                canvas.drawImage(ImageReader(photo), 0, 0, 500, 700)
            canvas.showPage()
        canvas.save()
    return buffer.getvalue()


def config(**values):
    return {
        'model': 'test-model',
        'base_url': None,
        'api_key': KEY,
        'effort': 'low',
        'supports_tools': True,
        'supports_images': True,
        'supports_pdf': True,
        'token_limit_parameter': 'max_tokens',
        'max_output_tokens': 1000,
        'timeout': 10,
        'max_pages': 3,
        'max_file_size': 1,
        'script': {},
        **values,
    }


@tagged('post_install', '-at_install')
class TestAnthropicProvider(BaseCase):

    def _ask(self, *answers, messages=None, tools=(), **values):
        with FakeAIServer(*answers) as server:
            provider = AnthropicProvider(config(base_url=server.url, **values))
            try:
                return provider.complete('system text', messages or [Message(role='user', text='hello')], tools)
            finally:
                self.requests = server.requests

    def test_request(self):
        pdf = make_pdf("Invoice")
        answer = self._ask(
            claude_answer({'type': 'text', 'text': 'Hi'}),
            messages=[Message(role='user', text='Read it', documents=[
                Document('a.pdf', 'application/pdf', pdf), Document('b.png', 'image/png', b'png'),
            ])],
            tools=[TOOL],
        )
        self.assertEqual(answer.text, 'Hi')
        self.assertEqual((answer.input_tokens, answer.output_tokens), (110, 20))
        request = self.requests[0]
        self.assertEqual(request['path'], '/v1/messages')
        self.assertIn(KEY, str(request['headers']))
        body = request['body']
        self.assertEqual(body['model'], 'test-model')
        self.assertEqual(body['output_config'], {'effort': 'low'})
        self.assertNotIn('temperature', body)
        self.assertTrue(body['tools'][0]['strict'])
        document, image, text = body['messages'][0]['content']
        self.assertEqual(document['type'], 'document')
        self.assertEqual(base64.b64decode(document['source']['data']), pdf)
        self.assertEqual(image['type'], 'image')
        self.assertEqual(text['text'], 'Read it')

    def test_pdf_with_right_to_left_text_is_drawn(self):
        """The text in such a PDF often has its numbers turned round, and the model would trust it."""
        pdf = Document('a.pdf', 'application/pdf', make_pdf("Invoice"))
        message = Message(role='user', documents=[pdf])
        text = 'odoo.addons.krafikov_ai_model_connector.providers.base.read_pdf_text'
        for found, images, kind in (("رقم الفاتورة", True, 'image'), ("رقم الفاتورة", False, 'document'), ("Счёт", True, 'document')):
            with patch(text, return_value=found):
                self._ask(claude_answer({'type': 'text', 'text': 'Hi'}), messages=[message], supports_images=images)
                self.assertEqual(self.requests[-1]['body']['messages'][0]['content'][0]['type'], kind)

    def test_tool_call_round_trip_keeps_thinking(self):
        thinking = {'type': 'thinking', 'thinking': '', 'signature': 'signed'}
        call = {'type': 'tool_use', 'id': 'toolu_1', 'name': 'lookup', 'input': {'name': 'x'}}
        question = Message(role='user', text='hello')
        answer = self._ask(claude_answer(thinking, call, stop_reason='tool_use'), tools=[TOOL])
        self.assertEqual(answer.tool_calls[0].arguments, {'name': 'x'})
        self._ask(
            claude_answer({'type': 'text', 'text': 'done'}),
            messages=[
                question,
                Message(role='assistant', answer=answer),
                Message(role='user', tool_results=[ToolResult('toolu_1', 'found', is_error=True)]),
            ],
            tools=[TOOL],
        )
        _question, assistant, results = self.requests[0]['body']['messages']
        self.assertEqual(assistant['content'][0]['signature'], 'signed')
        self.assertEqual(assistant['content'][1]['id'], 'toolu_1')
        self.assertEqual(results['content'][0]['tool_use_id'], 'toolu_1')
        self.assertTrue(results['content'][0]['is_error'])

    def test_errors(self):
        cases = [
            (claude_error(429, 'rate_limit_error', 'slow down'), AITemporaryError),
            (claude_error(529, 'overloaded_error', 'busy'), AITemporaryError),
            (claude_error(401, 'authentication_error', f'bad key {KEY}'), AIConfigurationError),
            (claude_error(400, 'invalid_request_error', 'bad'), AIConfigurationError),
            (claude_answer(stop_reason='refusal'), AIRefusalError),
            (claude_answer({'type': 'text', 'text': 'x'}, stop_reason='max_tokens'), AIResponseError),
        ]
        for answer, error_class in cases:
            with self.subTest(error=error_class, answer=answer), self.assertRaises(error_class) as caught:
                self._ask(answer)
            self.assertNotIn(KEY, str(caught.exception))
            # Retrying belongs to the queue of the caller.
            self.assertEqual(len(self.requests), 1)

    def test_server_not_reachable(self):
        provider = AnthropicProvider(config(base_url='http://127.0.0.1:1'))
        with self.assertRaises(AITemporaryError):
            provider.complete('system', [Message(role='user', text='hello')])

    def test_environment_cannot_redirect_documents(self):
        with FakeAIServer() as server, \
             patch.dict(os.environ, {'ANTHROPIC_BASE_URL': server.url}), \
             patch('anthropic.Anthropic', side_effect=InterruptedError) as client, \
             self.assertRaises(InterruptedError):
            AnthropicProvider(config()).complete('system', [Message(role='user', text='hello')])
        self.assertEqual(client.call_args.kwargs['base_url'], 'https://api.anthropic.com')

    def test_deadline(self):
        provider = AnthropicProvider(config(base_url='http://127.0.0.1:1'))
        with self.assertRaisesRegex(AITemporaryError, "time limit"):
            provider.complete('system', [Message(role='user', text='hello')], deadline=time.monotonic())


@tagged('post_install', '-at_install')
class TestOpenAICompatibleProvider(BaseCase):

    def _ask(self, *answers, messages=None, tools=(), **values):
        with FakeAIServer(*answers) as server:
            provider = OpenAICompatibleProvider(config(base_url=f'{server.url}/v1/', **values))
            try:
                return provider.complete('system text', messages or [Message(role='user', text='hello')], tools)
            finally:
                self.requests = server.requests

    def _ask_document(self, document, **values):
        self._ask(openai_answer('ok'), messages=[Message(role='user', documents=[document])], **values)
        return self.requests[0]['body']['messages'][1]['content']

    def test_request(self):
        answer = self._ask(openai_answer('Hi'), tools=[TOOL])
        self.assertEqual(answer.text, 'Hi')
        self.assertEqual((answer.input_tokens, answer.output_tokens), (50, 5))
        request = self.requests[0]
        self.assertEqual(request['path'], '/v1/chat/completions')
        self.assertEqual(request['headers']['authorization'], f'Bearer {KEY}')
        body = request['body']
        self.assertEqual(body['messages'][0], {'role': 'system', 'content': 'system text'})
        self.assertEqual(body['messages'][1], {'role': 'user', 'content': 'hello'})
        self.assertEqual(body['max_tokens'], 1000)
        self.assertEqual(body['tools'][0]['function']['name'], 'lookup')

    def test_local_server_without_key(self):
        self._ask(openai_answer('Hi'), api_key=None, token_limit_parameter='max_completion_tokens')
        self.assertNotIn('authorization', self.requests[0]['headers'])
        self.assertEqual(self.requests[0]['body']['max_completion_tokens'], 1000)

    def test_tool_call_round_trip(self):
        call = {'type': 'function', 'id': 'call_9', 'function': {'name': 'lookup', 'arguments': '{"name": "x"}'}}
        answer = self._ask(openai_answer(tool_calls=[call], finish_reason='tool_calls'), tools=[TOOL])
        self.assertEqual(answer.tool_calls[0].arguments, {'name': 'x'})
        self._ask(openai_answer('done'), messages=[
            Message(role='user', text='hello'),
            Message(role='assistant', answer=answer),
            Message(role='user', tool_results=[ToolResult('call_9', 'found')], text='go on'),
        ])
        messages = self.requests[0]['body']['messages']
        self.assertEqual(messages[2]['tool_calls'][0]['id'], 'call_9')
        self.assertEqual(messages[3], {'role': 'tool', 'tool_call_id': 'call_9', 'content': 'found'})
        self.assertEqual(messages[4], {'role': 'user', 'content': 'go on'})

    def test_invalid_tool_arguments_reach_the_caller(self):
        call = {'type': 'function', 'function': {'name': 'lookup', 'arguments': '{"name": '}}
        answer = self._ask(openai_answer(tool_calls=[call]), tools=[TOOL])
        self.assertEqual(answer.tool_calls[0].arguments, '{"name": ')
        self.assertEqual(answer.tool_calls[0].id, 'call_0')

    def test_pdf_is_sent_as_the_model_can_read_it(self):
        text = "Invoice INV-1 of Example Ltd, total 100.00 EUR, thank you"
        pdf = Document('a.pdf', 'application/pdf', make_pdf(text))
        self.assertEqual(self._ask_document(pdf)[0]['file']['filename'], 'a.pdf')
        self.assertIn(text, self._ask_document(pdf, supports_pdf=False))
        for image_format in ('JPEG', 'PNG'):
            scan = Document('scan.pdf', 'application/pdf', make_pdf(pages=2, image_format=image_format))
            content = self._ask_document(scan, supports_pdf=False)
            self.assertEqual([part['type'] for part in content], ['image_url', 'image_url'])
            prefix, data = content[0]['image_url']['url'].split(',')
            self.assertEqual(prefix, 'data:image/jpeg;base64')
            self.assertEqual(max(Image.open(io.BytesIO(base64.b64decode(data))).size), 1754)

    def test_pdf_with_unreliable_text_is_drawn(self):
        pdf = Document('a.pdf', 'application/pdf', make_pdf("Invoice"))
        broken = "ﺷﺮﻛﺔ النور للتجارة " * 5
        for text in (broken, "தமிழ் காகித நிறுவனம் " * 5, "\ue001\ue002 total " * 10):
            with patch('odoo.addons.krafikov_ai_model_connector.providers.base.PdfFileReader') as reader:
                reader.return_value.pages = [Mock(**{'extract_text.return_value': text})]
                self.assertEqual(self._ask_document(pdf, supports_pdf=False)[0]['type'], 'image_url')
        for text in ("Счёт №, ООО «Северный Ветер» " * 3, "上海华信纸业有限公司 " * 5, "አዲስ ወረቀት " * 5):
            with patch('odoo.addons.krafikov_ai_model_connector.providers.base.PdfFileReader') as reader:
                reader.return_value.pages = [Mock(**{'extract_text.return_value': text})]
                self.assertIn(text.strip(), self._ask_document(pdf, supports_pdf=False))

    def test_unreadable_documents(self):
        def ask(document, **values):
            OpenAICompatibleProvider(config(base_url='http://127.0.0.1:1', **values)).complete(
                'system', [Message(role='user', documents=[document])])

        scan = Document('scan.pdf', 'application/pdf', make_pdf())
        with self.assertRaisesRegex(AIConfigurationError, "no readable text"):
            ask(scan, supports_pdf=False, supports_images=False)
        with self.assertRaisesRegex(AIConfigurationError, "images"):
            ask(Document('a.png', 'image/png', b'x'), supports_images=False)
        with self.assertRaisesRegex(AIResponseError, "damaged"):
            ask(Document('a.pdf', 'application/pdf', b'no pdf'))

    def test_document_limits(self):
        big = Document('a.pdf', 'application/pdf', make_pdf("Invoice", pages=4))
        for supports_pdf in (True, False):
            with self.assertRaisesRegex(AIResponseError, "4 pages"):
                self._ask(messages=[Message(role='user', documents=[big])], supports_pdf=supports_pdf)
        large = Document('a.png', 'image/png', b'x' * (1024 * 1024 + 1))
        with self.assertRaisesRegex(AIResponseError, "larger than"):
            self._ask(messages=[Message(role='user', documents=[large])])
        self.assertFalse(self.requests)

    def test_errors(self):
        cases = [
            ((503, {'error': 'loading'}), AITemporaryError),
            ((404, {'error': f'no model {KEY}'}), AIConfigurationError),
            ((200, b'<html>'), AIResponseError),
            ((200, {'choices': []}), AIResponseError),
            (openai_answer('x', finish_reason='length'), AIResponseError),
            (openai_answer('x', finish_reason='content_filter'), AIRefusalError),
        ]
        for answer, error_class in cases:
            with self.subTest(error=error_class, answer=answer), self.assertRaises(error_class) as caught:
                self._ask(answer)
            self.assertNotIn(KEY, str(caught.exception))

    def test_redirect_is_not_followed(self):
        with FakeAIServer() as other, self.assertRaises(AIConfigurationError):
            self._ask((307, {}, {'Location': f'{other.url}/v1/chat/completions'}))
        self.assertFalse(other.requests)

    def test_model_without_tools_is_rejected(self):
        with self.assertRaisesRegex(AIConfigurationError, "tool calls"):
            self._ask(openai_answer('x'), tools=[TOOL], supports_tools=False)
        self.assertFalse(self.requests)


@tagged('post_install', '-at_install')
class TestScriptedProvider(BaseCase):

    def test_script(self):
        script = {
            'a.pdf': [{'tool_calls': [{'name': 'lookup', 'arguments': {'name': 'x'}}]}, {'text': 'done'}],
            '*': [{'error': 'refusal'}],
        }
        provider = ScriptedProvider(config(script=script))
        question = Message(role='user', documents=[Document('a.pdf', 'application/pdf', b'')])
        answer = provider.complete('system', [question], [TOOL])
        self.assertEqual(answer.tool_calls[0].name, 'lookup')
        conversation = [question, Message(role='assistant', answer=answer), Message(role='user', text='next')]
        self.assertEqual(provider.complete('system', conversation).text, 'done')
        with self.assertRaises(AIRefusalError):
            provider.complete('system', [Message(role='user', text='other')])
        with self.assertRaises(AIResponseError):
            provider.complete('system', [*conversation, *conversation[1:]])
