from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import BillAgentCommon


@tagged('post_install', '-at_install')
class TestAgentAccess(BillAgentCommon):

    def test_vendor_portal_gets_no_message_of_the_agent(self):
        bill = self.read_bill()
        portal = new_test_user(self.env, 'vendor_portal', 'base.group_portal', company_id=self.company.id)
        portal.partner_id.parent_id = self.vendor
        bill.sudo().message_subscribe(portal.partner_id.ids)
        self.assertFalse(bill.sudo().message_ids.filtered(
            lambda message: 'bill agent' in (message.body or '') and not message.is_internal and not message.subtype_id.internal
            and message.subtype_id != self.env.ref('mail.mt_note'),
        ))

    def test_connection_is_hidden(self):
        run = self.read_bill().sudo().krafikov_check_id
        with self.assertRaises(AccessError):
            run.with_user(self.approver).read(['connection_id'])
