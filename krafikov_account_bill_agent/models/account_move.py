from markupsafe import Markup

from odoo import models

DOCUMENT_TYPES = ('application/pdf', 'image/jpeg', 'image/png')


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _get_edi_decoder(self, file_data, new=False):
        decoder = super()._get_edi_decoder(file_data, new=new)
        if decoder and decoder.get('priority', 0) > 0:
            # A real electronic invoice is exact and free, so it always wins.
            return decoder
        move_type = self.move_type or self.env.context.get('default_move_type')
        company = self.company_id or self.env.company
        if (
            move_type not in self.get_purchase_types()
            or not company.krafikov_bill_agent_enabled
            or file_data['mimetype'] not in DOCUMENT_TYPES
            or not file_data.get('attachment')
        ):
            return decoder
        # A PDF is a better source than an image, which may be a logo.
        return {
            'priority': 2 if file_data['mimetype'] == 'application/pdf' else 1,
            'decoder': type(self)._krafikov_decode_with_agent,
        }

    def _krafikov_decode_with_agent(self, file_data, new=False):
        """Put the document into the queue of the agent. Called by Odoo's import of documents."""
        self.ensure_one()
        if self.state != 'draft' or self.invoice_line_ids:
            return self.env._("The bill already contains lines.")
        self._krafikov_queue_agent(file_data['attachment'])
        return None

    def _krafikov_queue_agent(self, attachment, **values):
        """Let the agent read the document in the background."""
        run = self._krafikov_create_check(attachment, kind='ai', state='queued', **values)
        self._krafikov_require_approval(run)
        run._trigger_worker()
        return run

    def _krafikov_post_summary(self):
        self.ensure_one()
        move = self.sudo()
        anomalies = move.krafikov_check_id.anomaly_ids.filtered(lambda anomaly: anomaly.state == 'open')
        labels = dict(anomalies._fields['code']._description_selection(self.env))
        body = Markup('<p>%s</p>') % self.env._(
            "The bill agent (%(model)s) read the document. Open anomalies: %(count)s",
            model=move.krafikov_check_id.model_name, count=len(anomalies),
        )
        if anomalies:
            body += Markup('<ul>%s</ul>') % Markup().join(
                Markup('<li><b>%s</b> %s</li>') % (labels[anomaly.code], anomaly.message)
                for anomaly in anomalies.sorted('severity_order', reverse=True)
            )
        move.message_post(body=body)
