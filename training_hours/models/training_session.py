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
SHARES_PATH = "ocs/v2.php/apps/files_sharing/api/v1/shares"
SHARE_TYPE_USER = 0
SHARE_TYPE_GROUP = 1
PERMISSION_READ = 1
PERMISSION_ALL = 31
ADMIN_GROUP = "admin"
FILE_ID_PROPFIND = (
    '<?xml version="1.0"?>'
    '<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"><d:prop><oc:fileid/></d:prop></d:propfind>'
)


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
    # Nextcloud id of the file, for the link of the portal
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

    def _get_dav_url(self, path):
        """WebDAV URL of a path of the admin files, without credentials."""
        api = self.env["nextcloud.api"]
        return f"{api._nextcloud_base_url()}/remote.php/dav/files/{api._nextcloud_admin_username()}{requote_uri(path)}"

    def _ensure_folder(self, folder_path):
        """Create the folder and its parents if the monthly cron has not created them yet."""
        path = ""
        for part in folder_path.strip("/").split("/"):
            path = f"{path}/{part}"
            self.env["res.partner"]._create_folder(self._get_dav_url(path))

    def upload_file(self, file, training_year=False):
        """Upload the certificate in the folder of the partner and share the folder.

        :raise UserError: if Nextcloud refused the file, so the caller can
            cancel the creation of the session
        """
        self.ensure_one()
        api = self.env["nextcloud.api"]
        folder_path = self._get_folder_path(training_year)
        self._ensure_folder(folder_path)
        url = self._get_dav_url(f"{folder_path}/{file.filename}")
        try:
            response = api._nextcloud_request("PUT", url, data=file.read())
            response.raise_for_status()
        except requests.exceptions.RequestException as e:
            _logger.error("Error creating nextcloud file %s: %s", url, e)
            raise UserError(_("The certificate could not be sent to Nextcloud.")) from e
        self.nextcloud_file_url = url
        # the member can open the file with its id because it is in the shared folder
        self.share_file_source = self._get_file_id(url)
        self._share_folder(folder_path, self.partner_id._get_nextcloud_uid(), SHARE_TYPE_USER, PERMISSION_READ)
        self._share_folder(folder_path, ADMIN_GROUP, SHARE_TYPE_GROUP, PERMISSION_ALL)

    def _get_partner_folder(self, partner) -> str:
        member_identification = f"{partner.member_identification}-" if partner.member_identification else ''
        partner_lastname = f"{partner.lastname}-" if partner.lastname else ''
        partner_firstname = partner.firstname if partner.firstname else ''
        return f"{member_identification}{partner_lastname}{partner_firstname}"

    def _get_file_id(self, url):
        """Nextcloud id of a file, or False if it could not be read."""
        try:
            response = self.env["nextcloud.api"]._nextcloud_request(
                "PROPFIND", url, headers={"Depth": "0"}, data=FILE_ID_PROPFIND,
            )
            response.raise_for_status()
            return ET.fromstring(response.content).find(".//{http://owncloud.org/ns}fileid").text
        except (requests.exceptions.RequestException, ET.ParseError, AttributeError) as e:
            _logger.error("Error reading the id of the nextcloud file %s: %s", url, e)
            return False

    def _is_folder_shared(self, folder_path, share_with, share_type):
        """Whether the folder is already shared: Nextcloud refuses to share it twice."""
        response = self.env["nextcloud.api"]._nextcloud_request(
            "GET", SHARES_PATH, params={"path": folder_path, "format": "json"},
        )
        response.raise_for_status()
        return any(
            str(share.get("share_with") or "").lower() == share_with.lower()
            and int(share.get("share_type", -1)) == share_type
            for share in response.json()["ocs"]["data"]
        )

    def _share_folder(self, folder_path, share_with, share_type, permissions):
        if not share_with:
            _logger.warning("Nextcloud folder %s not shared: the partner has no Nextcloud account", folder_path)
            return
        try:
            if self._is_folder_shared(folder_path, share_with, share_type):
                return
            response = self.env["nextcloud.api"]._nextcloud_request(
                "POST",
                SHARES_PATH,
                params={"format": "json"},
                data={
                    # the share API wants the real path, not an URL-encoded one
                    "path": folder_path,
                    "shareType": share_type,
                    "shareWith": share_with,
                    "permissions": permissions,
                },
            )
            response.raise_for_status()
        except (requests.exceptions.RequestException, ValueError, KeyError, TypeError) as e:
            # the certificate is saved: the folder can be shared by hand afterward
            _logger.error("Error sharing the nextcloud folder %s with %s: %s", folder_path, share_with, e)

    def get_share_url(self):
        if not self.share_file_source:
            return False
        return f"{self.env['ir.config_parameter'].sudo().get_param('nextcloud_teams.nextcloud_url')}/f/{self.share_file_source}"

    def delete_file(self):
        for record in self.filtered("nextcloud_file_url"):
            try:
                response = self.env["nextcloud.api"]._nextcloud_request("DELETE", record.nextcloud_file_url)
                response.raise_for_status()
            except (requests.exceptions.RequestException, UserError) as e:
                _logger.error("Error deleting nextcloud file %s: %s", record.nextcloud_file_url, e)
