from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.krafikov_account_vendor_wallet.lib.wallets import (
    NETWORKS,
    address_key,
    clean_address,
    is_valid,
)

PROTECTED_FIELDS = frozenset({'verified', 'verified_by_id', 'verified_on', 'verification_note'})
# Only code sets these fields.
INTERNAL_FIELDS = PROTECTED_FIELDS | {'entered_by_id'}
IDENTITY_FIELDS = frozenset({'partner_id', 'network', 'address', 'memo'})


class KrafikovPartnerWallet(models.Model):
    """A wallet of a vendor. It counts as known only after a person has confirmed it with the vendor."""
    _name = 'krafikov.partner.wallet'
    _description = "Vendor Wallet"
    _order = 'partner_id, verified desc, id desc'
    _rec_name = 'address'
    _rec_names_search = ['address', 'partner_id']

    partner_id = fields.Many2one(
        'res.partner', string="Vendor", required=True, index=True, ondelete='cascade',
        domain="[('parent_id', '=', False)]",
    )
    network = fields.Selection(
        selection=[(code, label) for code, (label, _format) in NETWORKS.items()], required=True,
        help="A transfer over another network than the one the vendor uses can be lost for good.",
    )
    address = fields.Char(required=True)
    address_key = fields.Char(compute='_compute_address_key', store=True, index=True)
    memo = fields.Char(string="Memo or Tag", help="Only if the vendor asks for one, for example for an account at an exchange.")
    active = fields.Boolean(default=True)
    entered_by_id = fields.Many2one(
        'res.users', readonly=True, copy=False, help="The person who entered or last changed the wallet.",
    )
    verified = fields.Boolean(readonly=True, copy=False)
    verified_by_id = fields.Many2one('res.users', readonly=True, copy=False)
    verified_on = fields.Datetime(readonly=True, copy=False)
    verification_note = fields.Char(string="How It Was Confirmed", readonly=True, copy=False)

    _unique_wallet = models.UniqueIndex(
        "(partner_id, network, address_key, COALESCE(memo, '')) WHERE active",
        "This wallet is already saved for the vendor.",
    )

    @api.depends('address')
    def _compute_address_key(self):
        for wallet in self:
            wallet.address_key = address_key(wallet.address)

    @api.depends('address', 'network')
    def _compute_display_name(self):
        for wallet in self:
            wallet.display_name = f'{wallet.address or ""} ({wallet._get_network_label()})'

    def _get_network_label(self):
        return NETWORKS[self.network][0] if self.network else ''

    @api.constrains('address', 'network')
    def _check_address(self):
        for wallet in self:
            if not is_valid(wallet.address, wallet.network):
                raise ValidationError(self.env._(
                    "%(address)s is not a valid address for %(network)s. Copy it again from the message of the vendor.",
                    address=wallet.address, network=wallet._get_network_label(),
                ))

    @api.model
    def _clean_values(self, vals):
        vals = dict(vals)
        if 'address' in vals:
            vals['address'] = clean_address(vals['address'])
        if 'memo' in vals:
            vals['memo'] = (vals['memo'] or '').strip() or False
        if vals.get('partner_id'):
            vals['partner_id'] = self.env['res.partner'].browse(vals['partner_id']).commercial_partner_id.id
        return vals

    def _check_protected(self, vals_list):
        names = {name for vals in vals_list for name in vals}
        names |= {key.removeprefix('default_') for key in self.env.context if key.startswith('default_')}
        if not self.env.su and names & INTERNAL_FIELDS:
            raise AccessError(self.env._("A wallet can only be verified with the button."))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_protected(vals_list)
        wallets = super().create([{**self._clean_values(vals), 'entered_by_id': self.env.uid} for vals in vals_list])
        for wallet in wallets:
            wallet._log(self.env._("Wallet added, not verified yet: %s", wallet.display_name))
        return wallets

    def write(self, vals):
        self._check_protected([vals])
        vals = self._clean_values(vals)
        edited = self.filtered(lambda wallet: any(
            (wallet[name].id if name == 'partner_id' else wallet[name]) != vals[name]
            for name in vals.keys() & IDENTITY_FIELDS
        ))
        if any(wallet.verified for wallet in edited):
            raise UserError(self.env._("A verified wallet cannot be changed. Archive it and add the new one."))
        if edited:
            # Whoever changes an address has entered it, and must not verify it.
            super(KrafikovPartnerWallet, edited).write({'entered_by_id': self.env.uid})
        if 'active' in vals:
            changed = self.filtered(lambda wallet: wallet.active != vals['active'])
            # A wallet that was given up must be confirmed again before it is used again.
            changed.filtered('verified').sudo().write(dict.fromkeys(PROTECTED_FIELDS, False))
            for wallet in changed:
                wallet._log(
                    self.env._("Wallet restored, not verified: %s", wallet.display_name) if vals['active']
                    else self.env._("Wallet archived: %s", wallet.display_name),
                )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_verified(self):
        if any(wallet.verified for wallet in self):
            raise UserError(self.env._("A verified wallet cannot be deleted. Archive it instead."))

    def _log(self, text):
        self.partner_id.sudo().message_post(body=text, author_id=self.env.user.partner_id.id)

    # -------------------------------------------------------------------------
    # Verification
    # -------------------------------------------------------------------------

    def _needs_separate_verifier(self):
        """Apply the strictest setting of all companies that can pay this vendor, whichever one the user is in."""
        vendor = self.sudo().partner_id
        companies = vendor.company_id or self.env['res.company'].sudo().search([])
        return any(companies.mapped('krafikov_wallet_separate_verifier'))

    def _check_can_verify(self):
        self.ensure_one()
        self.check_access('write')
        # Only a real person. Scheduled jobs run as the superuser.
        if self.env.uid == SUPERUSER_ID or not self.env.user.has_group(
            'krafikov_account_vendor_wallet.group_wallet_verifier',
        ):
            raise AccessError(self.env._("Only a wallet verifier can verify a wallet."))
        entered_by = self.sudo().entered_by_id or self.sudo().create_uid
        if entered_by == self.env.user and self._needs_separate_verifier():
            raise UserError(self.env._("You entered this wallet. Another person must verify it."))
        if self.verified or not self.active:
            raise UserError(self.env._("This wallet is not waiting for a verification."))

    def action_verify(self):
        self._check_can_verify()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Verify Wallet"),
            'res_model': 'krafikov.partner.wallet.verify',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_wallet_id': self.id},
        }

    def _verify(self, address, note):
        """Confirm the wallet. The verifier enters the address as the vendor gave it over another channel."""
        self._check_can_verify()
        note = (note or '').strip()
        if not note:
            raise UserError(self.env._("Write how the vendor confirmed the address."))
        if address_key(address) != self.address_key:
            raise UserError(self.env._("This is not the saved address. Do not pay, and clarify the difference with the vendor."))
        self.sudo().write({
            'verified': True,
            'verified_by_id': self.env.uid,
            'verified_on': fields.Datetime.now(),
            'verification_note': note,
        })
        self._log(self.env._("Wallet verified: %(wallet)s. %(note)s", wallet=self.display_name, note=note))
        self._on_verified()

    def _on_verified(self):
        """Called after a wallet was verified. Other modules can update what depends on it."""
