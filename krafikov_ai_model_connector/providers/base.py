import io
import time
from dataclasses import dataclass, field
from typing import Any, Literal

from PIL import Image, UnidentifiedImageError

from odoo.tools.pdf import PdfFileReader

IMAGE_TYPES = ('image/jpeg', 'image/png')
# Less text than this on a whole document means that it is a scan.
MIN_TEXT_LENGTH = 40


class AIError(Exception):
    """Base of all errors of this module. The message is safe to show to users."""


class AITemporaryError(AIError):
    """Trying the same request again later can help."""


class AIConfigurationError(AIError):
    """An administrator has to change something first."""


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
        except Exception as error:  # noqa: BLE001 - the library raises many types on damaged files
            raise AIResponseError("The PDF is damaged or protected with a password.") from error
        if len(pages) > self.config['max_pages']:
            raise AIResponseError(f"The PDF has {len(pages)} pages. The limit is {self.config['max_pages']}.")
        if self.config['supports_pdf']:
            return [document]
        try:
            text = '\n\n'.join(page.extract_text() or '' for page in pages).strip()
        except Exception:  # noqa: BLE001 - fall back to the page images
            text = ''
        if len(text) >= MIN_TEXT_LENGTH:
            return [f"Text of the document {document.name}:\n\n{text}"]
        if not self.config['supports_images']:
            raise AIConfigurationError("The PDF is a scan without text, and the selected AI model cannot read images.")
        images = self._extract_page_images(document, pages)
        if not images:
            raise AIResponseError("No text and no readable page image was found in the PDF.")
        return images

    def _extract_page_images(self, document, pages):
        """Scanners store each page as one image. Return the largest image of every page."""
        result = []
        for number, page in enumerate(pages, start=1):
            try:
                image = extract_largest_image(page)
                if image is None:
                    continue
                image.thumbnail((2000, 2000))
                buffer = io.BytesIO()
                image.convert('RGB').save(buffer, format='JPEG', quality=85)
            except Exception:  # noqa: BLE001 - damaged or unusual image, reported below
                continue
            result.append(Document(f'{document.name} page {number}', 'image/jpeg', buffer.getvalue()))
        if result and len(result) != len(pages):
            raise AIResponseError("Some pages of the scanned PDF cannot be converted to images.")
        return result


def extract_largest_image(page):
    """Return the largest image of a PDF page as a Pillow image, or None.

    Done here because the ``images`` of the PDF library ignores images whose filters are written as a list.
    """
    objects = page['/Resources'].get_object().get('/XObject')
    images = [
        image
        for image in (reference.get_object() for reference in (objects.get_object().values() if objects else ()))
        if image.get('/Subtype') == '/Image'
    ]
    if not images:
        return None
    image = max(images, key=lambda candidate: candidate['/Width'] * candidate['/Height'])
    data = image.get_data()
    try:
        # JPEG and fax pages are complete image files.
        return Image.open(io.BytesIO(data))
    except UnidentifiedImageError:
        pass
    space = image.get('/ColorSpace').get_object()
    if isinstance(space, list) and space[0] == '/ICCBased':
        channels = space[1].get_object()['/N']
    else:
        channels = {'/DeviceGray': 1, '/DeviceRGB': 3, '/DeviceCMYK': 4}[space]
    mode = '1' if image['/BitsPerComponent'] == 1 and channels == 1 else {1: 'L', 3: 'RGB', 4: 'CMYK'}[channels]
    return Image.frombytes(mode, (image['/Width'], image['/Height']), data)
