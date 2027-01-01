"""Comparison of printed texts with database values, in any script. Plain Python, without database access."""
import difflib
import re
import unicodedata

# Legal forms, after normalisation. They are left out of or abbreviated in names far too often to compare them.
LEGAL_FORMS = {
    # Latin script
    'ab', 'ag', 'as', 'bv', 'bvba', 'co', 'company', 'corp', 'corporation', 'eood', 'gmbh', 'inc', 'kg', 'lda',
    'limited', 'llc', 'ltd', 'ltda', 'nv', 'oy', 'plc', 'private', 'pvt', 'sa', 'sarl', 'sas', 'se', 'sl', 'spa',
    'srl', 'unipessoal', 'zoo',
    # Russian
    'ао', 'зао', 'ип', 'оао', 'ооо', 'пао',
    # Arabic
    'ذمم', 'شركة', 'شمم', 'شمع',
    # Amharic
    'ኃየተየግማ', 'ኃላፊነቱ', 'የተወሰነ', 'የግል', 'ማህበር', 'ማኅበር', 'አማ',
    # Tamil
    'பிரைவேட்', 'லிமிடெட்',
}
# Legal forms that consist of several words, or that scripts without spaces attach to the name.
LEGAL_PHRASES = [unicodedata.normalize('NFKC', phrase) for phrase in (
    # Chinese, simplified and traditional
    '股份有限公司', '有限责任公司', '有限責任公司', '有限公司',
    # Vietnamese, without accents
    'cong ty trach nhiem huu han mot thanh vien', 'cong ty trach nhiem huu han', 'cong ty tnhh mot thanh vien',
    'cong ty tnhh mtv', 'cong ty tnhh', 'cong ty co phan', 'cong ty cp',
    # Myanmar
    'ကုမ္ပဏီလီမိတက်', 'ကုမ္ပဏီ', 'လီမိတက်',
    # Russian
    'общество с ограниченнои ответственностью', 'акционерное общество',
)]
# In these scripts a mark above or below a letter is an accent. In others, such as Tamil and Myanmar, it is a vowel.
ACCENT_SCRIPTS = ('LATIN', 'GREEK', 'CYRILLIC', 'ARABIC')
SAME_LETTERS = str.maketrans({'đ': 'd', 'ø': 'o', 'ł': 'l', 'ı': 'i', 'ى': 'ي', 'ة': 'ه', 'ـ': ''})
NAME_SIMILARITY = 0.8
# In a shorter name, one letter can be all that distinguishes two companies.
MIN_SIMILAR_LENGTH = 8


def to_ascii_digits(value):
    """Replace the decimal digits of every script, for example Arabic, Myanmar or Tamil ones, with 0-9."""
    return ''.join(
        str(unicodedata.decimal(character)) if character.isdecimal() else character for character in value or ''
    )


def normalize_code(value):
    """Return an account number, VAT number or reference without spaces, punctuation and case."""
    value = unicodedata.normalize('NFKC', to_ascii_digits(value))
    return re.sub(r'[\W_]+', '', value).upper()


def same_vat(first, second):
    """Compare VAT numbers, of which one may lack the country code."""
    first, second = normalize_code(first), normalize_code(second)
    if not first or not second:
        return False
    return first == second or (
        re.sub(r'^[A-Z]{2}', '', first) == re.sub(r'^[A-Z]{2}', '', second)
        and not (first[:2].isalpha() and second[:2].isalpha())
    )


def _strip_accents(value):
    result = []
    base = ''
    for character in unicodedata.normalize('NFKD', value):
        if unicodedata.combining(character) or unicodedata.category(character) == 'Mn':
            if base.startswith(ACCENT_SCRIPTS):
                continue
        else:
            base = unicodedata.name(character, '')
        result.append(character)
    return unicodedata.normalize('NFKC', ''.join(result))


def normalize_name(value):
    """Return a company name without case, accents, punctuation and legal form. Other scripts are kept."""
    value = _strip_accents(to_ascii_digits(value).casefold()).translate(SAME_LETTERS)
    # Dots, also the Ethiopic ones, belong to abbreviations.
    value = re.sub(r'[.።·]', '', value)
    value = ' '.join(''.join(
        character if unicodedata.category(character)[0] in 'LMN' else ' ' for character in value
    ).split())
    short = value
    for phrase in LEGAL_PHRASES:
        # Scripts with spaces need whole words.
        pattern = rf'(?<!\w){re.escape(phrase)}(?!\w)' if unicodedata.name(phrase[0]).startswith(ACCENT_SCRIPTS) \
            else re.escape(phrase)
        short = re.sub(pattern, ' ', short)
    short = ' '.join(word for word in short.split() if word not in LEGAL_FORMS)
    return short or value


def same_name(first, second):
    """Tell whether two company names are equal apart from legal form, accents and small typing errors.

    A name and its transliteration or translation are not equal: that needs the judgement of a person.
    """
    first, second = normalize_name(first).replace(' ', ''), normalize_name(second).replace(' ', '')
    if not first or not second:
        return False
    if first == second:
        return True
    # One Chinese character is a whole word, so a single different one is not a typing error.
    if min(len(first), len(second)) < MIN_SIMILAR_LENGTH or 'CJK' in unicodedata.name(first[0], ''):
        return False
    return difflib.SequenceMatcher(None, first, second, autojunk=False).ratio() >= NAME_SIMILARITY
