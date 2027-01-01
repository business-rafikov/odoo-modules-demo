import base64

import anthropic

from .base import (
    AIConfigurationError,
    AIRefusalError,
    AIResponseError,
    AITemporaryError,
    Answer,
    Provider,
    ToolCall,
)

OFFICIAL_URL = 'https://api.anthropic.com'


class AnthropicProvider(Provider):
    """Claude models through the official SDK."""

    def _complete(self, system, messages, tools, timeout):
        if not self.config['api_key']:
            raise AIConfigurationError("No API key is set for the Anthropic connection.")
        client = anthropic.Anthropic(
            api_key=self.config['api_key'],
            # Always explicit: the SDK would otherwise follow ANTHROPIC_BASE_URL of the server.
            base_url=self.config['base_url'] or OFFICIAL_URL,
            timeout=timeout,
            # The caller puts the work back into its queue, which also survives a restart.
            max_retries=0,
        )
        try:
            with client:
                response = client.messages.create(
                    model=self.config['model'],
                    max_tokens=self.config['max_output_tokens'],
                    system=system,
                    messages=[self._convert_message(message) for message in messages],
                    tools=[{
                        'name': tool.name,
                        'description': tool.description,
                        'input_schema': tool.schema,
                        'strict': True,
                    } for tool in tools],
                    output_config={'effort': self.config['effort'] or 'medium'},
                    cache_control={'type': 'ephemeral'},
                )
        except anthropic.APITimeoutError as error:
            raise AITemporaryError("The AI service did not answer in time.") from error
        except anthropic.APIConnectionError as error:
            raise AITemporaryError("The AI service cannot be reached.") from error
        except anthropic.APIStatusError as error:
            raise self._error_from_status(error.status_code, error.message) from error
        except anthropic.AnthropicError as error:
            raise AIResponseError(f"The AI service gave an unreadable answer: {self._clean(error)}") from error
        return self._convert_response(response)

    def _convert_message(self, message):
        if message.role == 'assistant':
            # Unchanged, including thinking blocks, which the service checks.
            return {'role': 'assistant', 'content': message.answer.raw}
        content = [{
            'type': 'tool_result',
            'tool_use_id': result.call_id,
            'content': result.content,
            'is_error': result.is_error,
        } for result in message.tool_results]
        for document in message.documents:
            for part in self._prepare_document(document):
                if isinstance(part, str):
                    content.append({'type': 'text', 'text': part})
                else:
                    content.append({
                        'type': 'document' if part.mimetype == 'application/pdf' else 'image',
                        'source': {
                            'type': 'base64',
                            'media_type': part.mimetype,
                            'data': base64.b64encode(part.content).decode(),
                        },
                    })
        if message.text:
            content.append({'type': 'text', 'text': message.text})
        return {'role': 'user', 'content': content}

    def _convert_response(self, response):
        usage = response.usage
        tokens = {
            'input_tokens': (
                usage.input_tokens + (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0)
            ),
            'output_tokens': usage.output_tokens,
        }
        if response.stop_reason == 'refusal':
            raise AIRefusalError("The AI model declined to read this document.", **tokens)
        if response.stop_reason not in ('end_turn', 'tool_use', 'stop_sequence'):
            # Tool calls of an answer that was cut off can be incomplete and must not run.
            raise AIResponseError(f"The answer of the AI model is incomplete ({response.stop_reason}).", **tokens)
        return Answer(
            text=''.join(block.text for block in response.content if block.type == 'text'),
            tool_calls=[
                ToolCall(block.id, block.name, block.input)
                for block in response.content
                if block.type == 'tool_use'
            ] if response.stop_reason == 'tool_use' else [],
            **tokens,
            raw=response.content,
        )
