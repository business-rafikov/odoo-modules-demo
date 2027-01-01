{
    'name': 'Krafikov Link: Bill Agent and Stablecoin Payouts',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Before a payout, compare the wallet that the AI agent read on the invoice with the saved one',
    'author': 'Kamil Rafikov',
    'website': 'https://github.com/business-rafikov/odoo-modules-demo',
    'license': 'Other proprietary',
    'depends': ['krafikov_account_bill_agent', 'krafikov_account_bill_nowpayments'],
    'data': [
        'wizard/krafikov_stablecoin_payout_prepare_views.xml',
    ],
    'auto_install': True,
}
