from odoo import api, fields, models

from odoo.addons.krafikov_account_vendor_wallet.lib.wallets import NETWORKS


class KrafikovStablecoin(models.Model):
    """A stablecoin on one network, such as USDT on Tron."""
    _name = 'krafikov.stablecoin'
    _description = "Stablecoin"
    _order = 'sequence, id'

    name = fields.Char(compute='_compute_name', store=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    token = fields.Char(required=True, help="For example USDT. The coin must be worth one US dollar.")
    network = fields.Selection(
        selection=[(code, label) for code, (label, _format) in NETWORKS.items()], required=True,
    )
    code = fields.Char(
        string="NOWPayments Code", required=True,
        help="Code of the coin in the list of supported coins of NOWPayments, for example usdttrc20.",
    )

    _unique_code = models.Constraint('UNIQUE (code)', "This coin already exists.")

    @api.depends('token', 'network')
    def _compute_name(self):
        for coin in self:
            coin.name = f'{coin.token or ""} · {NETWORKS[coin.network][0] if coin.network else ""}'

    @api.model
    def _clean_values(self, vals):
        return {
            **vals,
            **({'code': (vals['code'] or '').strip().lower()} if 'code' in vals else {}),
            **({'token': (vals['token'] or '').strip().upper()} if 'token' in vals else {}),
        }

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._clean_values(vals) for vals in vals_list])

    def write(self, vals):
        return super().write(self._clean_values(vals))
