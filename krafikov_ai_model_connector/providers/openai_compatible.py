import base64
import json

import requests

from .base import (
    AIRefusalError,
    AIResponseError,
    AITemporaryError,
    Answer,
    Provider,
    ToolCall,
)


class OpenAICompatibleProvider(Provider):
    """Any server with the Chat Completions format: Ollama, vLLM, LM Studio and many paid services."""

    def _complete(self, system, messages, tools, timeout):
        payload = {
            'model': self.config['model'],
            'messages': [{'role': 'system', 'content': system}],
            self.config['token_limit_parameter']: self.config['max_output_tokens'],
        }
        for message in messages:
            payload['messages'] += self._convert_message(message)
        if tools:
            payload['tools'] = [{
                'type': 'function',
                'function': {'name': tool.name, 'description': tool.description, 'parameters': tool.schema},
            } for tool in tools]
        headers = {}
        if self.config['api_key']:
            headers['Authorization'] = f"Bearer {self.config['api_key']}"
        try:
            response = requests.post(
                self.config['base_url'].rstrip('/') + '/chat/completions',
                json=payload,
                headers=headers,
                timeout=timeout,
                # The document must only go to the address that the administrator entered.
                allow_redirects=False,
            )
        except requests.Timeout as error:
            raise AITemporaryError("The AI server did not answer in time.") from error
        except requests.ConnectionError as error:
            raise AITemporaryError("The AI server cannot be reached.") from error
        except requests.RequestException as error:
            raise AIResponseError(f"The request to the AI server failed: {self._clean(error)}") from error
        if response.status_code != 200:
            raise self._error_from_status(response.status_code, response.text)
        try:
            return self._convert_response(response.json())
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
            raise AIResponseError("The AI server gave an unreadable answer.") from error

    def _convert_message(self, message):
        if message.role == 'assistant':
            return [message.answer.raw]
        result = [{
            'role': 'tool',
            'tool_call_id': tool_result.call_id,
            'content': tool_result.content,
        } for tool_result in message.tool_results]
        content = []
        for document in message.documents:
            for part in self._prepare_document(document):
                if isinstance(part, str):
                    content.append({'type': 'text', 'text': part})
                    continue
                data_url = f'data:{part.mimetype};base64,{base64.b64encode(part.content).decode()}'
                if part.mimetype == 'application/pdf':
                    content.append({'type': 'file', 'file': {'filename': part.name, 'file_data': data_url}})
                else:
                    content.append({'type': 'image_url', 'image_url': {'url': data_url}})
        if message.text:
            content.append({'type': 'text', 'text': message.text})
        if content:
            only_text = all(part['type'] == 'text' for part in content)
            result.append({
                'role': 'user',
                # Plain text is understood by every server, a list of parts is not.
                'content': '\n\n'.join(part['text'] for part in content) if only_text else content,
            })
        return result

    def _convert_response(self, data):
        choice = data['choices'][0]
        message = choice['message']
        usage = data.get('usage') or {}
        tokens = {
            'input_tokens': int(usage.get('prompt_tokens') or 0),
            'output_tokens': int(usage.get('completion_tokens') or 0),
        }
        if message.get('refusal') or choice.get('finish_reason') == 'content_filter':
            raise AIRefusalError("The AI model declined to read this document.", **tokens)
        if choice.get('finish_reason') == 'length':
            raise AIResponseError("The answer of the AI model is incomplete (output limit reached).", **tokens)
        calls = []
        for index, call in enumerate(message.get('tool_calls') or []):
            arguments = call['function'].get('arguments') or '{}'
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    # Left as text: the caller reports it to the model as invalid arguments.
                    pass
            call['id'] = call.get('id') or f'call_{index}'
            calls.append(ToolCall(call['id'], call['function']['name'], arguments))
        raw = {'role': 'assistant', 'content': message.get('content') or ''}
        if calls:
            raw['tool_calls'] = message['tool_calls']
        return Answer(
            text=message.get('content') or '',
            tool_calls=calls,
            **tokens,
            raw=raw,
        )
