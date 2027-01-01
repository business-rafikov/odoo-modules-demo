{
    'name': 'Krafikov Bill Checks',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Find anomalies in vendor bills, flag them by amount and severity, and let a person approve them',
    'author': 'Kamil Rafikov',
    'website': 'https://github.com/business-rafikov/odoo-modules-demo',
    'license': 'Other proprietary',
    'depends': ['account', 'krafikov_common', 'krafikov_account_bill', 'krafikov_account_vendor_wallet'],
    'data': [
        'security/krafikov_bill_check_security.xml',
        'security/ir.access.csv',
        'data/mail_activity_type_data.xml',
        'wizard/krafikov_bill_reason_views.xml',
        'views/krafikov_bill_anomaly_views.xml',
        'views/krafikov_bill_check_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'krafikov_account_bill_check/static/src/**/*',
        ],
        'web.assets_tests': [
            'krafikov_account_bill_check/static/tests/tours/**/*',
        ],
    },
}
