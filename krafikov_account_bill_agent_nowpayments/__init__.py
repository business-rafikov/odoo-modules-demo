from . import models, wizard


def uninstall_hook(env):
    """Remove the stored credentials."""
    env['ir.config_parameter'].search([('key', '=like', 'krafikov_nowpayments.%')]).unlink()
