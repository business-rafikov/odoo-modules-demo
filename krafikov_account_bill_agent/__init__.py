from . import demo, models


def uninstall_hook(env):
    """Without the agent, nobody reads the waiting documents any more. The bills become normal drafts to check."""
    checks = env['krafikov.bill.check'].search([('state', 'in', ('queued', 'running'))])
    checks.write({
        'state': 'failed', 'note': env._("The bill agent was uninstalled before it read the document."),
    })
    checks.move_id._krafikov_refresh_checks()
