from . import models


def post_init_hook(env):
    """Give every existing company the default connection."""
    connection = env.ref('krafikov_ai_model_connector.connection_claude_haiku', raise_if_not_found=False)
    if connection:
        env['res.company'].search([('krafikov_ai_connection_id', '=', False)]).krafikov_ai_connection_id = connection
