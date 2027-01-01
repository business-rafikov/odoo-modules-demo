from decimal import Decimal

from odoo import api, models

from odoo.addons.krafikov_account_vendor_wallet.lib.wallets import (
    address_key,
    looks_alike,
    parse_network,
)

PAID_STATES = ('paid', 'in_payment', 'partial')
# In these states, money was sent or can still be sent.
SPENDING_STATES = ('sending', 'unknown', 'code', 'processing', 'failed', 'finished')


class KrafikovStablecoinPayoutRules(models.AbstractModel):
    """The checks before a payout. Plain calculations, which never ask an AI.

    A transfer of stablecoins is final. Other modules can add checks by extending :meth:`_get_checks`.
    """
    _name = 'krafikov.stablecoin.payout.rules'
    _inherit = 'krafikov.finding.rules'
    _description = "Checks before a Payout"

    @api.model
    def _get_checks(self):
        return [
            self._check_last_payment,
            self._check_printed_wallet,
            self._check_already_paid,
            self._check_shared_wallet,
            self._check_rate,
        ]

    @api.model
    def _evaluate(self, payout):
        payout = payout.sudo().with_company(payout.company_id)
        return [finding for check in self._get_checks() for finding in check(payout)]

    def _describe_address(self, address, network, memo):
        label = dict(self.env['krafikov.stablecoin']._fields['network']._description_selection(self.env)).get(network, network)
        text = f'{address} ({label})' if label else address
        return f'{text}, {self.env._("memo %s", memo)}' if memo else text

    def _check_last_payment(self, payout):
        """The wallet is new, or it changed since the last payment."""
        last = self.env['krafikov.stablecoin.payout'].sudo().search([
            ('partner_id', '=', payout.partner_id.id),
            ('company_id', '=', payout.company_id.id),
            ('state', '=', 'finished'),
            ('simulated', '=', payout.simulated),
            ('id', '!=', payout.id),
        ], order='finished_on desc, id desc', limit=1)
        found = self._describe_address(payout.address, payout.network, payout.memo)
        facts = [payout.partner_id.id, address_key(payout.address), payout.network, payout.memo or '']
        if not last:
            return [self._finding(
                'WALLET_NEW', 'blocking', facts,
                self.env._(
                    "Nothing was paid to this vendor in stablecoins yet. Make sure that the vendor confirmed the "
                    "wallet by phone, and think about a small first payment.",
                ),
                (self.env._("Wallet"), '', found),
            )]
        before = [payout.partner_id.id, address_key(last.address), last.network, last.memo or '']
        if before == facts:
            return []
        return [self._finding(
            'WALLET_CHANGED', 'blocking', [facts, before],
            self.env._(
                "The new wallet begins and ends like the last one, but it is a different one. This is a typical fraud.",
            ) if looks_alike(payout.address, last.address) else
            self.env._("The last payment to this vendor went to another wallet. Ask the vendor why it changed."),
            (self.env._("Wallet"), self._describe_address(last.address, last.network, last.memo), found),
        )]

    def _get_printed_wallets(self, payout):
        """Return the wallets on the invoice, one list per source. Other modules can add sources.

        Every source must name the saved wallet, so that one source cannot hide what another one found.
        """
        entered = [{
            'address': payout.printed_address, 'network': payout.printed_network or '', 'memo': payout.printed_memo or '',
        }] if payout.printed_address else []
        return [entered, payout.move_id._krafikov_get_read_wallets()]

    def _check_printed_wallet(self, payout):
        """The wallet on the invoice differs from the saved one that will be paid."""
        sources = [source for source in self._get_printed_wallets(payout) if source]
        saved = self._describe_address(payout.address, payout.network, payout.memo)
        if not sources:
            return [self._finding(
                'WALLET_NOT_PRINTED', 'warning', [payout.move_id.id],
                self.env._(
                    "The wallet on the invoice is not known. Compare the saved wallet with the invoice yourself.",
                ),
                (self.env._("Saved wallet"), '', saved),
            )]
        key = address_key(payout.address)

        def is_saved(wallet):
            network = parse_network(wallet['network'])
            return (
                address_key(wallet['address']) == key
                and (not network or network == payout.network)
                and wallet['memo'] == (payout.memo or '')
            )

        others = [wallet for source in sources if not any(map(is_saved, source)) for wallet in source]
        if not others:
            return []
        return [self._finding(
            'WALLET_DIFFERS', 'blocking',
            [key, payout.network, payout.memo or '', [[wallet['address'], wallet['network'], wallet['memo']] for wallet in others]],
            self.env._(
                "The wallet on the invoice is not the one saved for this vendor. One of them is wrong or forged. Ask "
                "the vendor on a phone number you already have.",
            ),
            *[(
                self.env._("Wallet on the invoice"), saved,
                self._describe_address(wallet['address'], wallet['network'], wallet['memo']),
            ) for wallet in others],
        )]

    def _check_already_paid(self, payout):
        """The bill looks like one that was paid already, by bank or in stablecoins."""
        bill = payout.move_id
        similar = self._find_same_documents(bill) | bill.duplicated_ref_ids.sudo()
        # Odoo's own search needs the same number or the same date. The same payment counts as well.
        payouts = self.env['krafikov.stablecoin.payout'].sudo().search([
            ('company_id', '=', payout.company_id.id),
            ('state', 'in', SPENDING_STATES),
            ('simulated', '=', payout.simulated),
            ('id', '!=', payout.id),
            '|', ('move_id', 'in', (similar | bill).ids),
            '&', ('partner_id', '=', payout.partner_id.id),
            '&', ('bill_amount', '=', payout.bill_amount), ('bill_invoice_date', '=', bill.invoice_date),
        ])
        paid = similar.filtered(lambda other: other.state == 'posted' and other.payment_state in PAID_STATES)
        if not paid and not payouts:
            return []
        return [self._finding(
            'DUPLICATE_PAID', 'blocking', [paid.sorted('id').ids, payouts.sorted('id').ids],
            self.env._("This bill looks like one that was already paid. Compare them before you pay again."),
            *[(self.env._("Paid bill"), '', self._describe_bill(other)) for other in paid.sorted('id')[:5]],
            *[(
                self.env._("Payout"), '', f'{other.name} · {self._describe_bill(other.move_id)}',
            ) for other in payouts.sorted('id')[:5]],
        )]

    def _check_shared_wallet(self, payout):
        others = self.env['krafikov.partner.wallet'].sudo().with_context(active_test=False).search([
            ('address_key', '=', address_key(payout.address)),
            ('partner_id', '!=', payout.partner_id.id),
        ]).partner_id
        if not others:
            return []
        return [self._finding(
            'WALLET_SHARED', 'blocking', [address_key(payout.address), others.sorted('id').ids],
            self.env._("The same wallet is saved for another vendor."),
            (self.env._("Vendor"), payout.partner_id.name, ', '.join(others.mapped('name'))),
        )]

    def _check_rate(self, payout):
        """Compare the quote with the rates in Odoo. A stablecoin is worth one US dollar."""
        expected = Decimal(str(payout._get_dollar_value()))
        quoted = Decimal(str(payout.coin_amount))
        limit = Decimal(str(payout.company_id.krafikov_payout_max_deviation)) / 100
        if expected and abs(quoted - expected) <= expected * limit:
            return []
        return [self._finding(
            'RATE_UNUSUAL', 'blocking', [f'{payout.coin_amount:.6f}', f'{payout.bill_amount:.6f}'],
            self.env._(
                "The quoted amount is far from the value of the bill in US dollars. Check the quote, and the exchange "
                "rates in Odoo.",
            ),
            (self.env._("US dollars"), f'{expected:.2f}', f'{quoted:.2f}'),
        )]
