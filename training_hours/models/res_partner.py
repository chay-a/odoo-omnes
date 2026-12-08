import logging

import requests
from requests.utils import requote_uri

from odoo import models

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _add_nextcloud_folder(self):
        partners = self.env["res.partner"].search([("membership_state", "=", "paid")])
        base_url = self._get_nextcloud_base_url('training_hours.nextcloud_initial_training_folder_path')
        for partner in partners:
            self._create_folder(self._get_partner_folder_url(base_url, partner))

    def _add_nextcloud_folder_for_lifelong_training(self):
        partners = self.env["res.partner"].search([("membership_state", "=", "paid")])
        training_years = self.env["training_year"].search([])
        base_url = self._get_nextcloud_base_url('training_hours.nextcloud_lifelong_training_folder_path')
        for training_year in training_years:
            year_url = f"{base_url}/{requote_uri(training_year.name)}"
            self._create_folder(year_url)
            for partner in partners:
                self._create_folder(self._get_partner_folder_url(year_url, partner))

    def _create_folder(self, url: str):
        api = self.env["nextcloud.api"]
        try:
            response = api._nextcloud_request("PROPFIND", url)
            if response.status_code == 404:
                response = api._nextcloud_request("MKCOL", url)
            response.raise_for_status()
        except requests.exceptions.RequestException as e:
            _logger.error("Error creating nextcloud folder %s: %s", url, e)

    def _get_partner_folder_url(self, nextcloud_base_url: str, partner) -> str:
        return f"{nextcloud_base_url}/{self._get_partner_folder(partner)}"

    def _get_partner_folder(self, partner) -> str:
        folder = self.env["training_session"]._get_partner_folder(partner)
        return requote_uri(folder)

    def _get_nextcloud_base_url(self, base_url_field) -> str:
        """WebDAV URL of the folder, without credentials."""
        api = self.env["nextcloud.api"]
        folder = (self.env['ir.config_parameter'].sudo().get_param(base_url_field) or "").strip("/")
        return f"{api._nextcloud_base_url()}/remote.php/dav/files/{api._nextcloud_admin_username()}/{requote_uri(folder)}"
