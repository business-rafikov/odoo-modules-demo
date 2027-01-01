{
    'name': 'Krafikov Bill Agent - Stablecoin Payouts with NOWPayments',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Pay vendor bills in stablecoins, with checks for wallet fraud and double payment before the money leaves',
    'author': 'Kamil Rafikov',
    'website': 'https://github.com/business-rafikov/odoo-modules-demo',
    'license': 'Other proprietary',
    'depends': ['krafikov_account_bill_agent'],
    'data': [
        'security/krafikov_stablecoin_security.xml',
        'security/ir.access.csv',
        'data/krafikov_stablecoin_data.xml',
        'data/ir_cron_data.xml',
        'data/mail_activity_type_data.xml',
        'wizard/krafikov_stablecoin_payout_wizard_views.xml',
        'views/krafikov_stablecoin_views.xml',
        'views/krafikov_stablecoin_payout_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'krafikov_account_bill_agent_nowpayments/static/src/**/*',
        ],
    },
    'uninstall_hook': 'uninstall_hook',
}
