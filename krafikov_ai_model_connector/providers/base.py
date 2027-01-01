import io
import math
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Literal

import pypdfium2

from odoo.tools.pdf import PdfFileReader

IMAGE_TYPES = ('image/jpeg', 'image/png')
# Less text than this on a whole document means that it is a scan.
MIN_TEXT_LENGTH = 40
MAX_UNKNOWN_SHARE = 0.02
# Of the supported languages, those whose text comes out of a PDF damaged. See needs_shaping().
SHAPED_SCRIPTS = ('ARABIC', 'MYANMAR', 'TAMIL')
PAGE_RESOLUTION = 150
MAX_IMAGE_SIDE = 2000
PDFIUM_LOCK = threading.Lock()


class AIError(Exception):
    """Base of all errors of this module. The message is safe to show to users.

    An answer that cannot be used was paid for too, so the error carries its tokens.
    """

    def __init__(self, message, input_tokens=0, output_tokens=0):
        super().__init__(message)
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


class AITemporaryError(AIError):
    """Trying the same request again later can help."""


class AIConfigurationError(AIError):
    """An administrator has to change something first."""


class AIBudgetError(AIError):
    """The budget of the company is used up.

    :param str period: ``hour``, ``day`` or ``month``
    :param datetime retry_at: when the next period begins, in UTC without time zone
    """

    def __init__(self, message, period, retry_at):
        super().__init__(message)
        self.period = period
        self.retry_at = retry_at


class AIRefusalError(AIError):
    """The model declined to answer."""


class AIResponseError(AIError):
    """The answer is incomplete or cannot be read."""


@dataclass(frozen=True)
class Limits:
    """Limits of one task. The defaults are those of a new company."""
    max_turns: int = 12
    max_tokens: int = 200_000
    time_limit: int = 100
    max_attempts: int = 3
    retry_delay: int = 5
    max_file_size: int = 15
    max_pages: int = 50


@dataclass
class Document:
    """A file for the model to read."""
    name: str
    mimetype: str
    content: bytes


@dataclass
class Tool:
    """A function the model may call. ``schema`` is the JSON Schema of its arguments."""
    name: str
    description: str
    schema: dict


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: Any


@dataclass
class ToolResult:
    call_id: str
    content: str
    is_error: bool = False


@dataclass
class Message:
    """One turn. A user turn has text, documents or tool results; an assistant turn has the answer."""
    role: Literal['user', 'assistant']
    text: str = ''
    documents: list[Document] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)
    answer: 'Answer | None' = None


@dataclass
class Answer:
    text: str = ''
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    # The answer exactly as the provider gave it, to be sent back unchanged in later turns.
    raw: Any = None


class Provider:
    def __init__(self, config):
        self.config = config

    def complete(self, system, messages, tools=(), deadline=None):
        if tools and not self.config['supports_tools']:
            raise AIConfigurationError("The selected AI model does not support tool calls, which this task needs.")
        return self._complete(system, messages, tools, self._get_timeout(deadline))

    def _complete(self, system, messages, tools, timeout):
        raise NotImplementedError

    def _get_timeout(self, deadline):
        timeout = self.config['timeout']
        if deadline is not None:
            timeout = min(timeout, deadline - time.monotonic())
        if timeout < 1:
            raise AITemporaryError("The time limit was reached before the AI model could answer.")
        return timeout

    def _clean(self, text):
        """Shorten a text of the provider and remove the key from it, in case the provider repeats it."""
        text = str(text)
        if self.config.get('api_key'):
            text = text.replace(self.config['api_key'], '***')
        return ' '.join(text.split())[:300]

    def _error_from_status(self, status, detail):
        detail = self._clean(detail)
        if status in (408, 409, 425, 429) or status >= 500:
            return AITemporaryError(f"The AI service is temporarily unavailable (HTTP {status}): {detail}")
        if status in (401, 403):
            return AIConfigurationError(f"The AI service refused the API key (HTTP {status}): {detail}")
        return AIConfigurationError(f"The AI service rejected the request (HTTP {status}): {detail}")

    def _prepare_document(self, document):
        """Return the parts of a document the model can read, each a ``str`` or a :class:`Document`."""
        if document.mimetype not in (*IMAGE_TYPES, 'application/pdf'):
            raise AIResponseError(f"Files of type {document.mimetype} cannot be read.")
        if len(document.content) > self.config['max_file_size'] * 1024 * 1024:
            raise AIResponseError(f"The file is larger than the limit of {self.config['max_file_size']} MB.")
        if document.mimetype in IMAGE_TYPES:
            if not self.config['supports_images']:
                raise AIConfigurationError("The selected AI model cannot read images.")
            return [document]
        try:
            pages = list(PdfFileReader(io.BytesIO(document.content), strict=False).pages)
        except Exception as error:
            raise AIResponseError("The PDF is damaged or protected with a password.") from error
        if len(pages) > self.config['max_pages']:
            raise AIResponseError(f"The PDF has {len(pages)} pages. The limit is {self.config['max_pages']}.")
        if self.config['supports_pdf'] and not (
            self.config['supports_images'] and has_right_to_left_text(read_pdf_text(document.content))
        ):
            return [document]
        try:
            text = '\n\n'.join(page.extract_text() or '' for page in pages).strip()
        except Exception:  # noqa: BLE001 - fall back to the page images
            text = ''
        readable = len(text) >= MIN_TEXT_LENGTH and is_readable(text)
        if readable and not (self.config['supports_images'] and needs_shaping(text)):
            return [f"Text of the document {document.name}:\n\n{text}"]
        if not self.config['supports_images']:
            raise AIConfigurationError("The PDF has no readable text, and the selected AI model cannot read images.")
        try:
            images = render_pages(document.content)
        except Exception as error:
            raise AIResponseError("The pages of the PDF cannot be converted to images.") from error
        return [
            Document(f'{document.name} page {number}', 'image/jpeg', image)
            for number, image in enumerate(images, start=1)
        ]


def clean_value(value):
    """Make a value from a model fit for the database, which refuses null characters, half characters and NaN."""
    if isinstance(value, str):
        return value.replace('\x00', '').encode(errors='replace').decode()
    if isinstance(value, dict):
        return {clean_value(key): clean_value(entry) for key, entry in value.items()}
    if isinstance(value, list):
        return [clean_value(entry) for entry in value]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def is_readable(text):
    """Tell whether the text of a PDF is real text. Fonts without a character table give meaningless signs."""
    unknown = sum(
        unicodedata.category(character) in ('Co', 'Cn', 'Cc') or character == '\ufffd'
        for character in text if not character.isspace()
    )
    return unknown <= MAX_UNKNOWN_SHARE * len(text)


def needs_shaping(text):
    """Tell whether the text has a script whose letters are stored in another order or form than they are drawn.

    The text of such a PDF usually comes out with letters reversed, misplaced or lost, which is hard to notice.
    """
    return any(unicodedata.name(character, '').startswith(SHAPED_SCRIPTS) for character in set(text))


def has_right_to_left_text(text):
    """Tell whether the text has letters such as Arabic ones.

    A PDF often stores such lines in the order in which they are drawn, and then a number like 2026-0731 comes
    out as 0731-2026.
    """
    return any(unicodedata.bidirectional(character) in ('R', 'AL') for character in set(text))


def read_pdf_text(content):
    """Return the text that a PDF contains, or an empty string if it has none that makes sense."""
    try:
        with PDFIUM_LOCK, pypdfium2.PdfDocument(content) as pdf:
            text = '\n'.join(page.get_textpage().get_text_range() for page in pdf).strip()
    except Exception:  # noqa: BLE001 - many kinds of damage, and a PDF without text is normal
        return ''
    return text if len(text) >= MIN_TEXT_LENGTH and is_readable(text) else ''


def render_pages(content):
    """Draw every page of a PDF, as JPEG files."""
    result = []
    # PDFium must not be used by several threads at once.
    with PDFIUM_LOCK, pypdfium2.PdfDocument(content) as pdf:
        for page in pdf:
            scale = min(PAGE_RESOLUTION / 72, MAX_IMAGE_SIDE / max(page.get_size()))
            buffer = io.BytesIO()
            page.render(scale=scale).to_pil().convert('RGB').save(buffer, format='JPEG', quality=85)
            result.append(buffer.getvalue())
    return result
