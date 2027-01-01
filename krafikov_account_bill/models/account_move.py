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

    def _krafikov_count_anomalies(self):
        """Tell how many anomalies the bill has, without saying which.

        Nothing is checked here. Modules that check bills extend this method.

        :return: dict with the numbers ``open``, those nobody solved, and ``accepted``, those accepted with a reason
        """
        self.ensure_one()
        return {'open': 0, 'accepted': 0}
