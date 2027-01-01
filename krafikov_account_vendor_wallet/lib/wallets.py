"""Wallet addresses of blockchains on which stablecoins are common. Plain Python, without database access.

The checks follow the public specifications: EIP-55 for Ethereum and its relatives, Base58Check for Tron and the
32 byte public key in Base58 for Solana.
"""
import hashlib
import re

from odoo.addons.krafikov_common.lib.matching import normalize_code

# Networks and the format of their addresses.
NETWORKS = {
    'tron': ("Tron (TRC-20)", 'tron'),
    'ethereum': ("Ethereum (ERC-20)", 'evm'),
    'bsc': ("BNB Smart Chain (BEP-20)", 'evm'),
    'polygon': ("Polygon", 'evm'),
    'arbitrum': ("Arbitrum One", 'evm'),
    'optimism': ("Optimism", 'evm'),
    'base': ("Base", 'evm'),
    'avalanche': ("Avalanche C-Chain", 'evm'),
    'solana': ("Solana", 'solana'),
}
NETWORK_NAMES = {
    'tron': ('TRON', 'TRX', 'TRC20', 'TRONTRC20', 'TRC20TRON'),
    'ethereum': ('ETHEREUM', 'ETH', 'ERC20', 'ETHEREUMERC20', 'ERC20ETHEREUM', 'ETHEREUMMAINNET'),
    'bsc': ('BSC', 'BNB', 'BEP20', 'BNBCHAIN', 'BNBSMARTCHAIN', 'BINANCESMARTCHAIN', 'BSCBEP20', 'BEP20BSC',
            'BNBSMARTCHAINBEP20', 'BINANCESMARTCHAINBEP20'),
    'polygon': ('POLYGON', 'MATIC', 'POLYGONPOS', 'POL'),
    'arbitrum': ('ARBITRUM', 'ARBITRUMONE', 'ARB'),
    'optimism': ('OPTIMISM', 'OP', 'OPMAINNET'),
    'base': ('BASE', 'BASEMAINNET'),
    'avalanche': ('AVALANCHE', 'AVAX', 'AVAXC', 'AVALANCHEC', 'AVALANCHECCHAIN'),
    'solana': ('SOLANA', 'SOL', 'SPL', 'SOLANASPL'),
}
BASE58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
EVM_ADDRESS = re.compile(r'0x[0-9a-fA-F]{40}')
TRON_PREFIX = 0x41
MASK = (1 << 64) - 1
# People compare the ends of an address. Attackers generate addresses whose ends match.
COMPARED_ENDS = 4


def _rotate(value, count):
    return ((value << count) | (value >> (64 - count))) & MASK if count else value


def _round_constants():
    """Generate the constants of the 24 rounds with the shift register of the specification."""
    register = 1
    for _round in range(24):
        constant = 0
        for exponent in range(7):
            if register & 1:
                constant |= 1 << ((1 << exponent) - 1)
            register <<= 1
            if register & 0x100:
                register ^= 0x171
        yield constant


ROUND_CONSTANTS = tuple(_round_constants())


def _permute(state):
    """Keccak-f[1600] on a dict (x, y) -> 64 bit number."""
    for constant in ROUND_CONSTANTS:
        parity = [state[x, 0] ^ state[x, 1] ^ state[x, 2] ^ state[x, 3] ^ state[x, 4] for x in range(5)]
        for x, y in state:
            state[x, y] ^= parity[(x - 1) % 5] ^ _rotate(parity[(x + 1) % 5], 1)
        moved = {(0, 0): state[0, 0]}
        x, y = 1, 0
        for step in range(24):
            moved[y, (2 * x + 3 * y) % 5] = _rotate(state[x, y], (step + 1) * (step + 2) // 2 % 64)
            x, y = y, (2 * x + 3 * y) % 5
        for x, y in state:
            state[x, y] = moved[x, y] ^ (~moved[(x + 1) % 5, y] & MASK & moved[(x + 2) % 5, y])
        state[0, 0] ^= constant


def keccak_256(data):
    """The hash of Ethereum. It differs from SHA3-256 of the standard library in its padding."""
    rate = 136
    padding = rate - len(data) % rate
    data += b'\x81' if padding == 1 else b'\x01' + bytes(padding - 2) + b'\x80'
    state = {(x, y): 0 for x in range(5) for y in range(5)}
    for start in range(0, len(data), rate):
        for index in range(rate // 8):
            offset = start + 8 * index
            state[index % 5, index // 5] ^= int.from_bytes(data[offset:offset + 8], 'little')
        _permute(state)
    return b''.join(state[index, 0].to_bytes(8, 'little') for index in range(4))


def evm_checksum(address):
    """Write an address with the capital letters of EIP-55, which serve as its checksum."""
    digits = address[2:].lower()
    digest = keccak_256(digits.encode()).hex()
    return '0x' + ''.join(
        digit.upper() if int(nibble, 16) >= 8 else digit for digit, nibble in zip(digits, digest, strict=False)
    )


def base58_decode(value):
    """Return the bytes, or None if there is a character that Base58 does not have."""
    number = 0
    for character in value:
        digit = BASE58.find(character)
        if digit < 0:
            return None
        number = number * 58 + digit
    zeros = len(value) - len(value.lstrip('1'))
    return bytes(zeros) + number.to_bytes((number.bit_length() + 7) // 8, 'big')


def base58_encode(data):
    number = int.from_bytes(data, 'big')
    result = ''
    while number:
        number, digit = divmod(number, 58)
        result = BASE58[digit] + result
    return '1' * (len(data) - len(data.lstrip(b'\x00'))) + result


def tron_address(key):
    """Build the address that belongs to 20 bytes."""
    payload = bytes([TRON_PREFIX]) + key
    return base58_encode(payload + hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4])


def clean_address(value):
    """Remove the spaces and line breaks of a printed address. Nothing else is corrected."""
    return ''.join((value or '').split())


def get_format(address):
    """Return 'evm', 'tron' or 'solana' if the address is valid, checksum included, else None."""
    address = clean_address(address)
    if EVM_ADDRESS.fullmatch(address):
        digits = address[2:]
        # Only an address with capital and small letters carries a checksum.
        mixed = digits != digits.lower() and digits != digits.upper()
        return 'evm' if not mixed or evm_checksum(address) == address else None
    if not 32 <= len(address) <= 44:
        return None
    data = base58_decode(address)
    if data is None:
        return None
    if len(data) == 25 and data[0] == TRON_PREFIX:
        return 'tron' if tron_address(data[1:21]) == address else None
    return 'solana' if len(data) == 32 else None


def is_valid(address, network):
    return network in NETWORKS and get_format(address) == NETWORKS[network][1]


def has_checksum(address):
    """Tell whether a typing error in this valid address would have been noticed."""
    return get_format(address) == 'tron' or (
        get_format(address) == 'evm' and evm_checksum(address) == clean_address(address)
    )


def address_key(address):
    """Return the form in which addresses are compared. Capitals matter, except in Ethereum addresses."""
    address = clean_address(address)
    return address.lower() if EVM_ADDRESS.fullmatch(address) else address


def parse_network(value):
    """Return the code of a network from its printed name, or an empty string."""
    code = normalize_code(value)
    return next((network for network, names in NETWORK_NAMES.items() if code in names), '')


def looks_alike(first, second):
    """Tell whether two different addresses have the same ends, as in address poisoning attacks."""
    first, second = (address_key(address).removeprefix('0x').removeprefix('T') for address in (first, second))
    return (
        first != second
        and first[:COMPARED_ENDS] == second[:COMPARED_ENDS]
        and first[-COMPARED_ENDS:] == second[-COMPARED_ENDS:]
    )
