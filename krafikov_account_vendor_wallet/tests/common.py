import hashlib

from odoo.addons.krafikov_account_vendor_wallet.lib.wallets import evm_checksum, tron_address


def make_address(text, network='tron'):
    """An address made from a text. Nobody has its key."""
    key = hashlib.sha256(text.encode()).digest()[:20]
    return tron_address(key) if network == 'tron' else evm_checksum('0x' + key.hex())
