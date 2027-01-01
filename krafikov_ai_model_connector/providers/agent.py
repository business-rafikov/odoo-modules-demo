import time
from dataclasses import dataclass, field

from .base import AIResponseError, AITemporaryError, Message, ToolResult

MAX_RESULT_LENGTH = 20_000


@dataclass
class AgentReport:
    """What an agent used and did. Filled while it runs, so it is also complete after an error."""
    turns: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    calls: list[dict] = field(default_factory=list)


def run_agent(provider, system, message, tools, call_tool, limits, report=None):
    """Let a model call tools until ``call_tool`` says that the task is finished.

    :param Provider provider: the model to use
    :param str system: instructions for the model
    :param Message message: the task
    :param tools: list of :class:`Tool` the model may call
    :param call_tool: function ``(name, arguments) -> (content, is_error, finished)``
    :param Limits limits: limits on turns, tokens and time
    :param AgentReport report: filled with what was used
    :rtype: AgentReport
    :raise AIError: when the task was not finished
    """
    report = report or AgentReport()
    names = {tool.name for tool in tools}
    deadline = time.monotonic() + limits.time_limit
    messages = [message]
    reminded = False
    while True:
        if report.turns >= limits.max_turns:
            raise AIResponseError(f"The AI model did not finish within {limits.max_turns} turns.")
        if report.input_tokens + report.output_tokens >= limits.max_tokens:
            raise AIResponseError(f"The AI model used more than the limit of {limits.max_tokens} tokens.")
        if time.monotonic() >= deadline:
            raise AITemporaryError(f"The AI model did not finish within {limits.time_limit} seconds.")
        answer = provider.complete(system, messages, tools, deadline=deadline)
        report.turns += 1
        report.input_tokens += answer.input_tokens
        report.output_tokens += answer.output_tokens
        messages.append(Message(role='assistant', answer=answer))
        if not answer.tool_calls:
            if reminded:
                raise AIResponseError("The AI model stopped without a result.")
            reminded = True
            messages.append(Message(role='user', text="The task is not finished. Continue by calling a tool."))
            continue
        results = []
        for call in answer.tool_calls:
            if call.name not in names:
                content, is_error, finished = "There is no such tool.", True, False
            elif not isinstance(call.arguments, dict):
                content, is_error, finished = "The arguments must be a valid JSON object.", True, False
            else:
                content, is_error, finished = call_tool(call.name, call.arguments)
            report.calls.append({'tool': str(call.name)[:100], 'arguments': call.arguments, 'error': is_error})
            if finished:
                return report
            results.append(ToolResult(call.id, content[:MAX_RESULT_LENGTH], is_error))
        messages.append(Message(role='user', tool_results=results))
