import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("krafikov_bill_agent_approval", {
    steps: () => [
        {
            content: "The panel shows the wrong total",
            trigger: ".o_krafikov_bill_agent_panel:contains('blocking the approval: 1'):has(.o_krafikov_flag.text-bg-danger) .o_krafikov_anomaly:contains('400.00')",
        },
        {
            content: "Posting is not offered",
            trigger: ".o_form_statusbar:not(:has(button[name='action_post']))",
        },
        {
            content: "Accept the anomaly",
            trigger: ".o_krafikov_accept",
            run: "click",
        },
        {
            content: "Write the reason",
            trigger: ".modal .o_field_widget[name='reason'] textarea",
            run: "edit Agreed with the vendor",
        },
        {
            content: "Confirm",
            trigger: ".modal button[name='action_confirm']:contains('Accept')",
            run: "click",
        },
        {
            content: "The reason is shown",
            trigger: "body:not(:has(.modal)) .o_krafikov_anomaly:contains('Agreed with the vendor')",
        },
        {
            content: "Approve",
            trigger: "button[name='action_krafikov_approve']",
            run: "click",
        },
        {
            content: "The approval is shown",
            trigger: ".o_krafikov_bill_agent_panel:contains('Approved by')",
        },
        {
            content: "Post",
            trigger: ".o_form_statusbar button[name='action_post']",
            run: "click",
        },
        {
            content: "The bill is posted",
            trigger: ".o_arrow_button_current:contains('Posted')",
        },
    ],
});
