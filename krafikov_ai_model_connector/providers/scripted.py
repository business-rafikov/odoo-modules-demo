from .base import (
    AIRefusalError,
    AIResponseError,
    AITemporaryError,
    Answer,
    Provider,
    ToolCall,
)

ERRORS = {
    'temporary': AITemporaryError,
    'refusal': AIRefusalError,
    'response': AIResponseError,
}


class ScriptedProvider(Provider):
    """Gives prepared answers instead of asking a model. For tests and the demo; uses no network.

    The script maps a document name, or ``*``, to a list of answers. An answer is an object with
    ``text``, with ``tool_calls`` (a list of ``name`` and ``arguments``) or with ``error``,
    and can state ``input_tokens`` and ``output_tokens``.
    """

    def _complete(self, system, messages, tools, timeout):
        names = [document.name for message in messages for document in message.documents]
        script = self.config['script']
        steps = next((script[name] for name in names if name in script), script.get('*', []))
        position = sum(message.role == 'assistant' for message in messages)
        if position >= len(steps):
            raise AIResponseError("The script has no answer for this document.")
        step = steps[position]
        if step.get('error'):
            raise ERRORS.get(step['error'], AIResponseError)(
                f"Scripted error: {step['error']}", step.get('input_tokens', 0), step.get('output_tokens', 0),
            )
        return Answer(
            text=step.get('text', ''),
            tool_calls=[
                ToolCall(f'call_{position}_{index}', call['name'], call.get('arguments', {}))
                for index, call in enumerate(step.get('tool_calls', []))
            ],
            input_tokens=step.get('input_tokens', 0),
            output_tokens=step.get('output_tokens', 0),
            raw=step,
        )
