from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _krafikov_get_read_wallets(self):
        """Return the wallets that were read on the document of the bill.

        Nothing is read here. Modules that know the contents of documents extend this method.

        :return: list of dicts with the texts ``address``, ``network`` and ``memo``, empty strings if not printed
        """
        self.ensure_one()
        return []
