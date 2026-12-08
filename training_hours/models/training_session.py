import logging
import xml.etree.ElementTree as ET

import requests
from requests.utils import requote_uri

from odoo import _, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

FOLDER_PARAMS = {
    "initial_learning": "training_hours.nextcloud_initial_training_folder_path",
    "lifelong_learning": "training_hours.nextcloud_lifelong_training_folder_path",
}


class TrainingSession(models.Model):
    _name = "training_session"
    _description = "Training Session"

    organisation = fields.Char(string="Organisation", required=True)
    type = fields.Selection(string="Type", selection=[("lifelong_learning", "Lifelong Learning"), ("initial_learning", "Initial Learning")], required=True)
    hours = fields.Float(string="Hours", required=True, help="ex. 2,5 for 2 hours and 30 minutes")
    year_id = fields.Many2one("training_year", string="Year", required=True)
    training_technique_ids = fields.Many2one(
        "training_technique", string="Training techniques", required=True,
    )
    partner_id = fields.Many2one("res.partner", string="Partner", required=True)
    # URL of the WebDAV file, without credentials
    nextcloud_file_url = fields.Char(string="Nextcloud file URL")
    share_file_source = fields.Char(string="Share file source")

    def _get_folder_path(self, training_year=False):
        """Path of the folder of the partner, from the root of the admin files, not URL-encoded."""
        self.ensure_one()
        folder = self.env["ir.config_parameter"].sudo().get_param(FOLDER_PARAMS[self.type]) or ""
        parts = [folder.strip("/")]
        if self.type == "lifelong_learning":
            parts.append(str(training_year))
        parts.append(self._get_partner_folder(self.partner_id))
        return "/" + "/".join(parts)

    def upload_file(self, file, training_year=False):
        """Upload the certificate in the folder of the partner and share it.

        :raise UserError: if Nextcloud refused the file, so the caller can
            cancel the creation of the session
        """
        self.ensure_one()
        api = self.env["nextcloud.api"]
        file_path = f"{self._get_folder_path(training_year)}/{file.filename}"
        url = f"{api._nextcloud_base_url()}/remote.php/dav/files/{api._nextcloud_admin_username()}{requote_uri(file_path)}"
        try:
            response = api._nextcloud_request("PUT", url, data=file.read())
            response.raise_for_status()
        except requests.exceptions.RequestException as e:
            _logger.error("Error creating nextcloud file %s: %s", url, e)
            raise UserError(_("The certificate could not be sent to Nextcloud.")) from e
        self.nextcloud_file_url = url
        # the share API wants the real path, not an URL-encoded one
        self._share_file(file_path, self.partner_id._get_nextcloud_uid(), share_type="0", share_permissions="1")
        self._share_file(file_path, 'admin', share_type="1", share_permissions="31")

    def _get_partner_folder(self, partner) -> str:
        member_identification = f"{partner.member_identification}-" if partner.member_identification else ''
        partner_lastname = f"{partner.lastname}-" if partner.lastname else ''
        partner_firstname = partner.firstname if partner.firstname else ''
        return f"{member_identification}{partner_lastname}{partner_firstname}"

    def _share_file(self, file_path: str, share_with: str, share_type: str = "0", share_permissions="1"):
        if not share_with:
            return
        try:
            response = self.env["nextcloud.api"]._nextcloud_request(
                "POST",
                "ocs/v2.php/apps/files_sharing/api/v1/shares",
                data=dict(
                    path=file_path,
                    shareType=share_type,
                    shareWith=share_with,
                    permissions=share_permissions,
                ),
            )
            response.raise_for_status()
            data = ET.fromstring(response.text).find("data")
            self.share_file_source = data.find('file_source').text
        except (requests.exceptions.RequestException, ET.ParseError, AttributeError) as e:
            _logger.error("Error creating nextcloud share %s: %s", file_path, e)

    def get_share_url(self):
        return f"{self.env['ir.config_parameter'].sudo().get_param('nextcloud_teams.nextcloud_url')}/f/{self.share_file_source}"

    def delete_file(self):
        for record in self.filtered("nextcloud_file_url"):
            try:
                response = self.env["nextcloud.api"]._nextcloud_request("DELETE", record.nextcloud_file_url)
                response.raise_for_status()
            except (requests.exceptions.RequestException, UserError) as e:
                _logger.error("Error deleting nextcloud file %s: %s", record.nextcloud_file_url, e)
