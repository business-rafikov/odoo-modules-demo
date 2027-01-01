import { Component, onMounted, onWillUnmount, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const REFRESH_INTERVAL = 5000;
const ALERT_CLASSES = { blocking: "danger", warning: "warning", info: "info" };

export class BillCheckPanel extends Component {
    static template = "krafikov_account_bill_check.BillCheckPanel";

    props = useProps(standardFieldProps);

    setup() {
        this.action = useService("action");
        let timer;
        onMounted(() => {
            timer = setInterval(() => this.refreshWhileReading(), REFRESH_INTERVAL);
        });
        onWillUnmount(() => clearInterval(timer));
    }

    get panel() {
        return this.props.record.data[this.props.name] || { anomalies: [] };
    }

    get isReading() {
        return ["queued", "running"].includes(this.panel.check_state);
    }

    get title() {
        const panel = this.panel;
        if (panel.check_state === "queued" && panel.note) {
            return _t("The document is waiting to be read. This page updates by itself.");
        }
        if (this.isReading) {
            return _t("The document is being read. This page updates by itself.");
        }
        if (panel.check_state === "failed") {
            return _t("The document could not be read. Fill in the bill by hand.");
        }
        if (panel.approval === "rejected") {
            return _t("This bill was rejected.");
        }
        if (panel.approval === "outdated") {
            return _t("The bill was changed after its approval. It must be approved again.");
        }
        if (panel.approval === "approved") {
            return _t("Approved by %s", panel.approved_by);
        }
        if (panel.blocking_count) {
            return _t("Open anomalies: %(open)s, blocking the approval: %(blocking)s", {
                open: panel.open_count,
                blocking: panel.blocking_count,
            });
        }
        if (panel.open_count) {
            return _t("Open anomalies: %s. Compare the bill with the document before you approve it.", panel.open_count);
        }
        return _t("No anomalies found. Compare the bill with the document before you approve it.");
    }

    get alertClass() {
        const panel = this.panel;
        if (this.isReading) {
            return "alert-info";
        }
        if (panel.check_state === "failed" || panel.approval === "outdated") {
            return "alert-warning";
        }
        if (panel.approval === "rejected") {
            return "alert-danger";
        }
        if (panel.approval === "approved") {
            return "alert-success";
        }
        return `alert-${ALERT_CLASSES[panel.severity] || "success"}`;
    }

    get flagClass() {
        return this.panel.flag === "red" ? "text-bg-danger" : "text-bg-warning";
    }

    badgeClass(anomaly) {
        return anomaly.state === "open"
            ? `text-bg-${ALERT_CLASSES[anomaly.severity]}`
            : "text-bg-secondary";
    }

    canAccept(anomaly) {
        return this.panel.can_accept && anomaly.state === "open" && anomaly.severity === "blocking";
    }

    async refreshWhileReading() {
        const record = this.props.record;
        if (this.isReading && record.resId && !(await record.isDirty())) {
            await record.load();
        }
    }

    async acceptAnomaly(anomaly) {
        if (!(await this.props.record.save())) {
            return;
        }
        await this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Accept Anomaly"),
                res_model: "krafikov.bill.reason",
                views: [[false, "form"]],
                target: "new",
                context: { default_anomaly_id: anomaly.id },
            },
            { onClose: () => this.props.record.load() }
        );
    }
}

export const billCheckPanel = {
    component: BillCheckPanel,
    displayName: _t("Bill Checks Panel"),
    supportedTypes: ["json"],
};

registry.category("fields").add("krafikov_bill_check_panel", billCheckPanel);
