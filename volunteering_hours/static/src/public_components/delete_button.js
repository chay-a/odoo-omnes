import {Component} from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";

export class DeleteButton extends Component{
    static template = "volunteering_hours.DeleteButton";
    static props = {
        volunteeringYear: { type: Number, optional: false },
        volunteeringId: { type: Number, optional: false },
        currentYear: { type: Number, optional: false },
    }

    get deleteTitle() {
        return this.props.volunteeringYear == this.props.currentYear
            ? _t("Delete")
            : _t("Cannot delete sessions from past years");
    }

    async onDelete(evt) {
        const response = await rpc(`/my/volunteering/delete/${evt.currentTarget.dataset.volunteering_id}`)
        window.location.href = response.redirect_url
    }
}

registry
    .category("public_components")
    .add("volunteering_hours.DeleteButton", DeleteButton);