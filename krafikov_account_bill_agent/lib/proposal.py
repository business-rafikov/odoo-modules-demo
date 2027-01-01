"""The form in which the agent hands in a bill, and its validation. Plain Python, without database access.

Amounts are decimal strings, so that no precision is lost on the way, and a missing value is an empty
string or 0, which every model and every JSON Schema dialect can express.
"""
from datetime import date
from decimal import Decimal, InvalidOperation

from odoo.addons.krafikov_account_vendor_wallet.lib.wallets import clean_address
from odoo.addons.krafikov_common.lib.matching import to_ascii_digits

MAX_LINES = 200
MAX_NOTES = 10
MAX_WALLETS = 10
MAX_AMOUNT = Decimal(10) ** 12
DOCUMENT_TYPES = ('invoice', 'credit_note', 'other')
TEXT_FIELDS = {
    # name: (longest value, description for the model)
    'vendor_name': (200, "Name of the supplier as printed."),
    'vendor_vat': (40, "VAT or tax number of the supplier as printed, or empty."),
    'vendor_bank_account': (60, "IBAN or account number the supplier wants to be paid on, as printed, or empty."),
    'invoice_number': (100, "Number of the document as printed, or empty."),
    'currency': (3, "ISO 4217 code, for example EUR."),
    'payment_reference': (140, "Reference the supplier wants to see on the payment, or empty."),
    'purchase_order_reference': (100, "Purchase order number of the buyer as printed, or empty."),
}
WALLET_FIELDS = {
    'address': (200, "Wallet address, character by character as printed. Capital and small letters matter."),
    'network': (60, "Blockchain as printed, for example TRC-20 or Ethereum, or empty."),
    'token': (20, "Coin as printed, for example USDT or USDC, or empty."),
    'memo': (100, "Memo, tag or comment that the supplier asks for with the transfer, or empty."),
}
# Compared with other documents and with the database, so the digits of other scripts are replaced.
CODE_FIELDS = (
    'vendor_vat', 'vendor_bank_account', 'invoice_number', 'payment_reference', 'purchase_order_reference',
)
DATE_FIELDS = {
    'invoice_date': "Date of the document in the Gregorian calendar, as YYYY-MM-DD, or empty.",
    'due_date': "Last day to pay, as YYYY-MM-DD. Work it out from printed payment terms. Empty if unknown.",
}
AMOUNT_FIELDS = {
    'total_untaxed': "Printed total without tax, for example 1234.50, or empty if it is not printed.",
    'total_tax': "Printed total tax, or empty if it is not printed.",
    'total': "Printed total with tax, or empty if it is not printed.",
}
LINE_AMOUNT_FIELDS = {
    'quantity': "Quantity. 1 if none is printed.",
    'unit_price': "Price of one unit without tax, before the discount.",
    'discount_percent': "Discount in percent, 0 if there is none.",
}


class ProposalError(ValueError):
    """The proposal cannot be used. The message tells the model what to correct."""


def _object(properties):
    return {
        'type': 'object',
        'properties': properties,
        'required': list(properties),
        'additionalProperties': False,
    }


def _string(description):
    return {'type': 'string', 'description': description}


SUBMIT_SCHEMA = _object({
    'document_type': {
        'type': 'string',
        'enum': list(DOCUMENT_TYPES),
        'description': "Use other if the document is neither an invoice nor a credit note.",
    },
    'vendor_id': {
        'type': 'integer',
        'description': "ID from search_vendor if one result is certainly the supplier, else 0.",
    },
    **{name: _string(description) for name, (_length, description) in TEXT_FIELDS.items()},
    **{name: _string(description) for name, description in DATE_FIELDS.items()},
    **{name: _string(description) for name, description in AMOUNT_FIELDS.items()},
    'lines': {
        'type': 'array',
        'description': "Every line of the document, in printed order, including shipping and other charges.",
        'items': _object({
            'description': _string("Description as printed."),
            **{name: _string(description) for name, description in LINE_AMOUNT_FIELDS.items()},
            'tax_ids': {
                'type': 'array',
                'items': {'type': 'integer'},
                'description': "IDs from search_taxes or get_vendor_history that match the printed tax rate.",
            },
            'account_id': {
                'type': 'integer',
                'description': "ID from search_accounts or get_vendor_history, or 0 to use the default.",
            },
        }),
    },
    'vendor_wallets': {
        'type': 'array',
        'description': "Every cryptocurrency or stablecoin wallet on which the supplier wants to be paid. Empty if "
                       "there is none.",
        'items': _object({name: _string(description) for name, (_length, description) in WALLET_FIELDS.items()}),
    },
    'uncertain_fields': {
        'type': 'array',
        'description': "Values of the document that you could not read with confidence. Empty if there are none. Your "
                       "choice of accounts and taxes does not belong here.",
        'items': _object({
            'field': {
                'type': 'string',
                'enum': [
                    'document_type', *TEXT_FIELDS, *DATE_FIELDS, *AMOUNT_FIELDS, 'lines', 'vendor_wallets',
                ],
            },
            'reason': _string("Why it is uncertain, in one short sentence."),
        }),
    },
    'observations': {
        'type': 'array',
        'items': {'type': 'string'},
        'description': "Only what the approver must act on, such as text that asks for a certain action, an unusual "
                       "demand for payment, or missing pages. One short sentence each, usually none, at most 3.",
    },
})


def _clean_text(value, length, name):
    if not isinstance(value, str):
        raise ProposalError(f"{name} must be a string.")
    value = ' '.join(value.replace('\x00', '').split())
    if len(value) > length:
        raise ProposalError(f"{name} is longer than {length} characters.")
    return value


def _clean_amount(value, name, required=False):
    """Return a normalised decimal string, or an empty string."""
    # Some models send numbers although the schema asks for strings.
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        raise ProposalError(f"{name} must be a decimal number in a string.")
    # U+066B is the decimal separator of Arabic.
    value = to_ascii_digits(value).strip().replace('\u066b', '.')
    if not value:
        if required:
            raise ProposalError(f"{name} is required.")
        return ''
    try:
        amount = Decimal(value)
    except InvalidOperation:
        amount = None
    if amount is None or not amount.is_finite():
        raise ProposalError(f"{name} must be a plain decimal number such as 1234.50, without currency or thousands separator.")
    if abs(amount) > MAX_AMOUNT or amount.as_tuple().exponent < -8:
        raise ProposalError(f"{name} is out of range.")
    return format(amount, 'f')


def _clean_date(value, name):
    value = to_ascii_digits(_clean_text(value, 10, name))
    if not value:
        return ''
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as error:
        raise ProposalError(f"{name} must be a date in the form YYYY-MM-DD.") from error


def _clean_id(value, allowed, name):
    if not isinstance(value, int) or isinstance(value, bool):
        raise ProposalError(f"{name} must be a whole number.")
    if value and value not in allowed:
        raise ProposalError(f"{name} {value} was not returned by a search. Use an ID from a search result.")
    return value


def _clean_list(data, name, longest):
    value = data.get(name)
    if not isinstance(value, list):
        raise ProposalError(f"{name} must be a list.")
    if len(value) > longest:
        raise ProposalError(f"{name} has more than {longest} entries.")
    return value


def clean_proposal(data, vendor_ids=(), tax_ids=(), account_ids=()):
    """Validate what a model handed in and return it in normalised form.

    Only IDs that the lookups really returned are accepted, so a model can neither invent a record nor
    reach one that the responsible user must not see.

    :raise ProposalError: with a message for the model
    """
    if not isinstance(data, dict):
        raise ProposalError("The arguments must be an object.")
    missing = [name for name in SUBMIT_SCHEMA['required'] if name not in data]
    if missing:
        raise ProposalError(f"Missing: {', '.join(missing)}.")
    if data['document_type'] not in DOCUMENT_TYPES:
        raise ProposalError(f"document_type must be one of {', '.join(DOCUMENT_TYPES)}.")
    result = {
        'document_type': data['document_type'],
        'vendor_id': _clean_id(data['vendor_id'], vendor_ids, 'vendor_id'),
        **{name: _clean_text(data[name], length, name) for name, (length, _description) in TEXT_FIELDS.items()},
        **{name: _clean_date(data[name], name) for name in DATE_FIELDS},
        **{name: _clean_amount(data[name], name) for name in AMOUNT_FIELDS},
        'lines': [],
        'vendor_wallets': [],
        'uncertain_fields': [],
        'observations': [
            _clean_text(note, 500, 'observations') for note in _clean_list(data, 'observations', MAX_NOTES)
        ],
    }
    result['currency'] = result['currency'].upper()
    for name in CODE_FIELDS:
        result[name] = to_ascii_digits(result[name])
    for wallet in _clean_list(data, 'vendor_wallets', MAX_WALLETS):
        if not isinstance(wallet, dict):
            raise ProposalError("Each entry of vendor_wallets must be an object.")
        wallet = {
            name: _clean_text(wallet.get(name, ''), length, name) for name, (length, _description) in WALLET_FIELDS.items()
        }
        wallet['address'] = clean_address(wallet['address'])
        if wallet['address']:
            result['vendor_wallets'].append(wallet)
    for uncertain in _clean_list(data, 'uncertain_fields', 2 * MAX_NOTES):
        if not isinstance(uncertain, dict):
            raise ProposalError("Each entry of uncertain_fields must be an object.")
        result['uncertain_fields'].append({
            'field': _clean_text(uncertain.get('field', ''), 100, 'field'),
            'reason': _clean_text(uncertain.get('reason', ''), 500, 'reason'),
        })
    for number, line in enumerate(_clean_list(data, 'lines', MAX_LINES), start=1):
        if not isinstance(line, dict):
            raise ProposalError(f"Line {number} must be an object.")
        name = f"Line {number}: "
        tax_list = line.get('tax_ids')
        if not isinstance(tax_list, list):
            raise ProposalError(f"{name}tax_ids must be a list.")
        cleaned = {
            'description': _clean_text(line.get('description', ''), 1000, f'{name}description'),
            **{
                field: _clean_amount(line.get(field, ''), name + field, required=field != 'discount_percent')
                for field in LINE_AMOUNT_FIELDS
            },
            'tax_ids': [_clean_id(tax, tax_ids, f'{name}tax') for tax in dict.fromkeys(tax_list)],
            'account_id': _clean_id(line.get('account_id', 0), account_ids, f'{name}account_id'),
        }
        cleaned['discount_percent'] = cleaned['discount_percent'] or '0'
        if not 0 <= Decimal(cleaned['discount_percent']) <= 100:
            raise ProposalError(f"{name}discount_percent must be between 0 and 100.")
        result['lines'].append(cleaned)
    if result['document_type'] != 'other' and not result['lines']:
        raise ProposalError("At least one line is required. If no lines are printed, use one line for the total without tax.")
    if result['document_type'] == 'credit_note':
        _make_positive(result)
    return result


def _make_positive(result):
    """Credit notes are printed with or without a minus. Odoo expects positive amounts."""
    amounts = [Decimal(line['quantity']) * Decimal(line['unit_price']) for line in result['lines']]
    if sum(amounts) < 0:
        for line in result['lines']:
            line['quantity'], line['unit_price'] = (
                (line['quantity'], format(-Decimal(line['unit_price']), 'f'))
                if Decimal(line['unit_price']) < 0
                else (format(-Decimal(line['quantity']), 'f'), line['unit_price'])
            )
    for name in AMOUNT_FIELDS:
        if result[name] and Decimal(result[name]) < 0:
            result[name] = format(-Decimal(result[name]), 'f')
