{
    'name': 'Krafikov Vendor Wallets',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Register of vendor wallets for stablecoins, each verified with the vendor by a person',
    'author': 'Kamil Rafikov',
    'website': 'https://github.com/business-rafikov/odoo-modules-demo',
    'license': 'Other proprietary',
    'depends': ['account', 'krafikov_common'],
    'data': [
        'security/krafikov_vendor_wallet_security.xml',
        'security/ir.access.csv',
        'wizard/krafikov_partner_wallet_verify_views.xml',
        'views/krafikov_partner_wallet_views.xml',
        'views/res_config_settings_views.xml',
    ],
}
