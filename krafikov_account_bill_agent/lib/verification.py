"""Confirm the most important values that an AI read. Plain Python, without database access.

A PDF often contains its text, so a value can be looked up there without any AI. For images, scans and
right-to-left text, the AI is asked a second time, in a new conversation that does not know the first answer.
"""
import io
import re
import unicodedata
from decimal import Decimal, InvalidOperation

from PIL import Image

from odoo.addons.krafikov_common.lib.matching import normalize_code, to_ascii_digits

from .proposal import AMOUNT_FIELDS

CONFIRMED_CODES = ('invoice_number', 'vendor_bank_account')
CONFIRMED_FIELDS = (*CONFIRMED_CODES, 'total')
# The longer side in pixels. Below it, small print of complex scripts was misread in the test with real AI.
SMALL_IMAGE = 1000
GROUPED = re.compile(r'\d{1,}\.\d{3}')

CONFIRM_SCHEMA = {
    'type': 'object',
    'properties': {
        'invoice_number': {'type': 'string', 'description': "Number of the document, or empty if none is printed."},
        'vendor_bank_account': {
            'type': 'string', 'description': "IBAN or account number of the supplier, or empty if none is printed.",
        },
        'total': {
            'type': 'string',
            'description': "Total with tax, as a plain number such as 1234.50, or empty if none is printed.",
        },
    },
    'required': list(CONFIRMED_FIELDS),
    'additionalProperties': False,
}


def _pattern(characters):
    """Match the characters with single separators between them, but not as a part of something longer."""
    inner = r"[\s\-./,'’_]{0,2}".join(map(re.escape, characters))
    return rf"(?<![0-9A-Z])(?<![0-9A-Z][\-./,'_]){inner}(?![\-./,'_]?[0-9A-Z])"


def _amount_digits(value):
    """Return the ways to print an amount, as digits without separators."""
    amount = abs(Decimal(value)).normalize()
    decimals = max(0, -amount.as_tuple().exponent)
    return {format(amount, f'.{places}f').replace('.', '') for places in {decimals, max(2, decimals)}}


def is_in_text(name, value, text):
    """Tell whether a value stands in the text of the document, whatever its separators and digits are."""
    text = unicodedata.normalize('NFKC', to_ascii_digits(text)).upper()
    if name in CONFIRMED_CODES:
        return bool(re.search(_pattern(normalize_code(value)), text))
    return any(re.search(_pattern(digits), text) for digits in _amount_digits(value))


def find_unconfirmed(proposal, text):
    """Return the names of the important values that were read, but do not stand in the text."""
    return [
        name for name in CONFIRMED_FIELDS
        if proposal[name] and not (text and is_in_text(name, proposal[name], text))
    ]


def is_same(name, first, second):
    if name in CONFIRMED_CODES:
        return normalize_code(first) == normalize_code(second)
    try:
        # Credit notes are printed with or without a minus.
        return abs(Decimal(first)) == abs(Decimal(to_ascii_digits(second).strip().replace('\u066b', '.')))
    except InvalidOperation:
        return False


def correct_separators(proposal):
    """Turn totals such as 6996.000 into 6996000, but only if the lines prove that the dot separates thousands.

    :return: whether something was corrected
    """
    values = {name: proposal[name] for name in AMOUNT_FIELDS if proposal[name]}
    grouped = {name for name, value in values.items() if GROUPED.fullmatch(value)}
    if not grouped:
        return False
    fixed = {name: Decimal(value.replace('.', '') if name in grouped else value) for name, value in values.items()}
    lines = sum(
        Decimal(line['quantity']) * Decimal(line['unit_price']) * (1 - Decimal(line['discount_percent']) / 100)
        for line in proposal['lines']
    )
    untaxed = fixed.get('total_untaxed', lines)
    if abs(untaxed - lines) > 1:
        return False
    if 'total' in fixed and abs(fixed['total'] - untaxed - fixed.get('total_tax', 0)) > 1:
        return False
    if 'total' not in fixed and 'total_tax' in grouped:
        return False
    proposal.update({name: format(fixed[name], 'f') for name in grouped})
    return True


def get_small_size(content):
    """Return the width and height of an image that is small, else ``None``."""
    try:
        with Image.open(io.BytesIO(content)) as image:
            return image.size if max(image.size) < SMALL_IMAGE else None
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
