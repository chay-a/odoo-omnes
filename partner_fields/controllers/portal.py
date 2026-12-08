from odoo.addons.website_membership_extension.controllers.portal import CustomerPortalExtension


class CustomerPortalExtension(CustomerPortalExtension):
    def _get_readonly_fields(self):
        # shown read-only in the form: filled by the association, not by the member
        return super()._get_readonly_fields() + ['naturopath_school', 'naturopath_qualification']
