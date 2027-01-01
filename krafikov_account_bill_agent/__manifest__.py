{
    'name': 'Krafikov Bill Agent',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'AI agent that reads supplier invoices and drafts the bills, which are then checked and approved by a person',
    'author': 'Kamil Rafikov',
    'website': 'https://github.com/business-rafikov/odoo-modules-demo',
    'license': 'Other proprietary',
    'depends': ['account', 'krafikov_common', 'krafikov_ai_model_connector', 'krafikov_account_vendor_wallet', 'krafikov_account_bill_check'],
    'data': [
        'data/ir_cron_data.xml',
        'views/account_move_views.xml',
        'views/krafikov_bill_check_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'demo': [
        'demo/krafikov_bill_agent_demo.xml',
    ],
    'uninstall_hook': 'uninstall_hook',
}
