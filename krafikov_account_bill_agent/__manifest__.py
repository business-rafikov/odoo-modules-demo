{
    'name': 'Krafikov Bill Agent',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'AI agent that drafts vendor bills, flags anomalies and waits for a person to approve',
    'author': 'Kamil Rafikov',
    'website': 'https://github.com/business-rafikov/odoo-modules-demo',
    'license': 'Other proprietary',
    'depends': ['krafikov_ai_model_connector', 'account'],
    'data': [
        'security/krafikov_bill_agent_security.xml',
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'data/mail_activity_type_data.xml',
        'wizard/krafikov_bill_agent_reason_views.xml',
        'wizard/krafikov_partner_wallet_verify_views.xml',
        'views/krafikov_bill_agent_anomaly_views.xml',
        'views/krafikov_bill_agent_run_views.xml',
        'views/krafikov_partner_wallet_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'demo': [
        'demo/krafikov_bill_agent_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'krafikov_account_bill_agent/static/src/**/*',
        ],
        'web.assets_tests': [
            'krafikov_account_bill_agent/static/tests/tours/**/*',
        ],
    },
}
