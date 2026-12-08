from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _get_translation_frontend_modules_name(cls):
        """Send the translations of the OWL components of the portal to the website pages."""
        mods = super()._get_translation_frontend_modules_name()
        return mods + ['volunteering_hours']
