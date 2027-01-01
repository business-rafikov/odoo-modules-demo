"""Provider-neutral interface to AI models. Nothing here depends on invoices or on the Odoo ORM."""
from .agent import AgentReport, run_agent
from .anthropic_provider import AnthropicProvider
from .base import (
    AIBudgetError,
    AIConfigurationError,
    AIError,
    AIRefusalError,
    AIResponseError,
    AITemporaryError,
    Answer,
    Document,
    Limits,
    Message,
    Provider,
    Tool,
    ToolCall,
    ToolResult,
    has_right_to_left_text,
    read_pdf_text,
    render_pages,
)
from .openai_compatible import OpenAICompatibleProvider
from .scripted import ScriptedProvider
