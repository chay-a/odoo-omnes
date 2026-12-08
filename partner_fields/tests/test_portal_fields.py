from odoo.tests import TransactionCase, tagged

from odoo.addons.partner_fields.controllers.portal import CustomerPortalExtension


@tagged("post_install", "-at_install")
class TestPortalFields(TransactionCase):

    def test_naturopath_fields_are_readonly_not_mandatory(self):
        controller = CustomerPortalExtension()
        readonly = controller._get_readonly_fields()
        mandatory = controller._get_mandatory_fields()
        for field_name in ("naturopath_school", "naturopath_qualification", "siret"):
            self.assertIn(field_name, readonly)
            self.assertNotIn(field_name, mandatory)
