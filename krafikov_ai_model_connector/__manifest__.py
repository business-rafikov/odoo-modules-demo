{
    'name': 'Krafikov AI Model Connector',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Connect Odoo to external or local AI models',
    'author': 'Kamil Rafikov',
    'website': 'https://github.com/business-rafikov/odoo-modules-demo',
    'license': 'Other proprietary',
    'depends': ['base_setup'],
    'external_dependencies': {'python': ['anthropic', 'pypdfium2']},
    'data': [
        'security/ir.access.csv',
        'data/krafikov_ai_connection_data.xml',
        'views/krafikov_ai_connection_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
}
