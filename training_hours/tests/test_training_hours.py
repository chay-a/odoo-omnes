import datetime
import json
from unittest.mock import MagicMock, patch

import requests

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

FILE_ID_RESPONSE = (
    b'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">'
    b"<d:response><d:propstat><d:prop><oc:fileid>4242</oc:fileid></d:prop></d:propstat></d:response></d:multistatus>"
)


class TrainingHoursCommon:

    @classmethod
    def _setup_data(cls):
        params = cls.env["ir.config_parameter"].sudo()
        params.set_param("nextcloud_teams.nextcloud_url", "https://cloud.example.com")
        params.set_param("nextcloud_teams.nextcloud_admin_username", "admin")
        params.set_param("nextcloud_teams.nextcloud_admin_password", "s3cret")
        params.set_param("training_hours.nextcloud_initial_training_folder_path", "Formations initiales")
        params.set_param("training_hours.nextcloud_lifelong_training_folder_path", "Formations continues")
        cls.member = new_test_user(cls.env, login="th_member", password="th_member", groups="base.group_portal")
        cls.member.partner_id.write({"firstname": "Hélène", "lastname": "Dupont"})
        cls.member.oauth_uid = "th_member"
        cls.other = new_test_user(cls.env, login="th_other", password="th_other", groups="base.group_portal")
        cls.year = cls.env["training_year"].create({"name": "2026"})
        cls.technique = cls.env["training_technique"].create({"name": "Massage"})
        session_model = cls.env["training_session"]
        cls.member_session = session_model.create(cls._session_values(cls.member.partner_id))
        cls.other_session = session_model.create(cls._session_values(cls.other.partner_id))

    @classmethod
    def _session_values(cls, partner, training_type="lifelong_learning"):
        return {
            "organisation": "School",
            "type": training_type,
            "hours": 2.5,
            "year_id": cls.year.id,
            "training_technique_ids": cls.technique.id,
            "partner_id": partner.id,
        }

    def _patch_api(self, status_ok=True, shares=()):
        """Same answer to every call: folder found, file id 4242, folder shared with `shares`."""
        response = MagicMock(status_code=207, content=FILE_ID_RESPONSE)
        response.json.return_value = {"ocs": {"data": list(shares)}}
        if not status_ok:
            response.raise_for_status.side_effect = requests.exceptions.HTTPError("500")
        mock = MagicMock(return_value=response)
        return patch.object(self.registry["nextcloud.api"], "_nextcloud_request", mock), mock


@tagged("post_install", "-at_install")
class TestTrainingHours(TrainingHoursCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_data()

    def test_portal_user_reads_only_own_sessions(self):
        sessions = self.env["training_session"].with_user(self.member).search([])
        self.assertEqual(sessions, self.member_session)
        with self.assertRaises(AccessError):
            self.other_session.with_user(self.member).read(["nextcloud_file_url"])
        with self.assertRaises(AccessError):
            self.other_session.with_user(self.member).unlink()

    def _upload(self, **patch_kwargs):
        patcher, mock = self._patch_api(**patch_kwargs)
        file = MagicMock(filename="attestation 1.pdf")
        file.read.return_value = b"%PDF"
        with patcher:
            self.member_session.upload_file(file, self.year.name)
        return mock

    @staticmethod
    def _calls(mock, method):
        return [c for c in mock.call_args_list if c.args[0] == method]

    def test_upload_url_has_no_credentials(self):
        mock = self._upload()
        put = self._calls(mock, "PUT")[0]
        self.assertEqual(
            put.args[1],
            "https://cloud.example.com/remote.php/dav/files/admin/Formations%20continues/2026/"
            "Dupont-H%C3%A9l%C3%A8ne/attestation%201.pdf",
        )
        self.assertNotIn("s3cret", self.member_session.nextcloud_file_url)

    def test_upload_shares_the_folder(self):
        mock = self._upload()
        shares = [c.kwargs["data"] for c in self._calls(mock, "POST")]
        # the folder of the partner, not the file, with its real path
        self.assertEqual(shares, [
            {"path": "/Formations continues/2026/Dupont-Hélène", "shareType": 0, "shareWith": "th_member", "permissions": 1},
            {"path": "/Formations continues/2026/Dupont-Hélène", "shareType": 1, "shareWith": "admin", "permissions": 31},
        ])
        # the link of the portal opens the file through its id
        self.assertEqual(self.member_session.share_file_source, "4242")
        self.assertEqual(self.member_session.get_share_url(), "https://cloud.example.com/f/4242")

    def test_folder_already_shared_is_not_shared_again(self):
        mock = self._upload(shares=[
            {"share_with": "TH_member", "share_type": 0},
            {"share_with": "admin", "share_type": 1},
        ])
        self.assertFalse(self._calls(mock, "POST"))
        self.assertTrue(self._calls(mock, "PUT"))

    def test_missing_folders_are_created_before_the_upload(self):
        patcher, mock = self._patch_api()
        mock.return_value.status_code = 404  # nothing exists yet
        file = MagicMock(filename="a.pdf")
        file.read.return_value = b"%PDF"
        with patcher:
            self.member_session.upload_file(file, self.year.name)
        base = "https://cloud.example.com/remote.php/dav/files/admin/"
        self.assertEqual([c.args[1] for c in self._calls(mock, "MKCOL")], [
            base + "Formations%20continues",
            base + "Formations%20continues/2026",
            base + "Formations%20continues/2026/Dupont-H%C3%A9l%C3%A8ne",
        ])
        methods = [c.args[0] for c in mock.call_args_list]
        self.assertLess(methods.index("MKCOL"), methods.index("PUT"))

    def test_member_without_nextcloud_account(self):
        self.member.oauth_uid = False
        mock = self._upload()
        # only the admins get the folder, the certificate is still saved
        self.assertEqual([c.kwargs["data"]["shareWith"] for c in self._calls(mock, "POST")], ["admin"])
        self.assertTrue(self.member_session.nextcloud_file_url)

    def test_share_error_does_not_cancel_the_upload(self):
        patcher, mock = self._patch_api()
        ok = mock.return_value
        failed = MagicMock()
        failed.raise_for_status.side_effect = requests.exceptions.HTTPError("403")
        mock.side_effect = lambda method, url, **kw: failed if method == "POST" else ok
        file = MagicMock(filename="a.pdf")
        file.read.return_value = b"%PDF"
        with patcher:
            self.member_session.upload_file(file, self.year.name)
        self.assertTrue(self.member_session.nextcloud_file_url)

    def test_no_link_without_file_id(self):
        self.member_session.share_file_source = False
        self.assertFalse(self.member_session.get_share_url())

    def test_initial_learning_path(self):
        session = self.env["training_session"].create(self._session_values(self.member.partner_id, "initial_learning"))
        self.assertEqual(session._get_folder_path("2026"), "/Formations initiales/Dupont-Hélène")

    def test_upload_error_is_raised(self):
        patcher, _mock = self._patch_api(status_ok=False)
        file = MagicMock(filename="a.pdf")
        file.read.return_value = b"%PDF"
        with patcher, self.assertRaises(UserError):
            self.member_session.upload_file(file, self.year.name)

    def test_add_current_year(self):
        years = self.env["training_year"]
        years._add_current_year()
        years._add_current_year()
        current = years.search([("name", "=", str(datetime.date.today().year))])
        self.assertEqual(len(current), 1)

    def test_settings_can_be_saved_without_folders(self):
        params = self.env["ir.config_parameter"].sudo()
        params.set_param("training_hours.nextcloud_initial_training_folder_path", False)
        self.env["res.config.settings"].create({}).execute()


@tagged("post_install", "-at_install")
class TestTrainingHoursPortal(TrainingHoursCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_data()

    def _delete(self, session):
        return self.url_open(
            f"/my/training/delete/{session.id}",
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": {}}),
            headers={"Content-Type": "application/json"},
        )

    def test_cannot_delete_session_of_another_member(self):
        self.authenticate("th_member", "th_member")
        patcher, _mock = self._patch_api()
        with patcher:
            self._delete(self.other_session)
        self.assertTrue(self.other_session.exists())

    def test_delete_own_session(self):
        self.authenticate("th_member", "th_member")
        patcher, _mock = self._patch_api()
        with patcher:
            self._delete(self.member_session)
        self.assertFalse(self.member_session.exists())

    def _post_new(self, **extra):
        data = {
            "csrf_token": http.Request.csrf_token(self),
            "organisation": "Posted school",
            "type": "initial_learning",
            "hours": "3,5",
            "year_id": str(self.year.id),
            "training_technique_ids": str(self.technique.id),
            **extra,
        }
        return self.url_open(
            "/my/training/new",
            data=data,
            files={"file": ("cert.pdf", b"%PDF-1.4", "application/pdf")},
        )

    def test_create_ignores_fields_not_in_the_form(self):
        self.authenticate("th_member", "th_member")
        patcher, _mock = self._patch_api()
        with patcher:
            self._post_new(partner_id=str(self.other.partner_id.id), share_file_source="hacked")
        session = self.env["training_session"].search([("organisation", "=", "Posted school")])
        self.assertEqual(len(session), 1)
        self.assertEqual(session.partner_id, self.member.partner_id)
        self.assertEqual(session.hours, 3.5)
        self.assertEqual(session.share_file_source, "4242")

    def test_upload_failure_creates_nothing(self):
        self.authenticate("th_member", "th_member")
        patcher, _mock = self._patch_api(status_ok=False)
        with patcher:
            response = self._post_new()
        self.assertIn("error=upload", response.url)
        self.assertFalse(self.env["training_session"].search([("organisation", "=", "Posted school")]))

    def test_missing_field_creates_nothing(self):
        self.authenticate("th_member", "th_member")
        patcher, _mock = self._patch_api()
        with patcher:
            self._post_new(organisation="")
        self.assertFalse(self.env["training_session"].search([("partner_id", "=", self.member.partner_id.id), ("type", "=", "initial_learning")]))

    def test_pager_keeps_the_year(self):
        self.authenticate("th_member", "th_member")
        for _i in range(13):
            self.env["training_session"].create(self._session_values(self.member.partner_id))
        response = self.url_open(f"/my/training_hours?selected_year={self.year.id}")
        self.assertIn(f"/my/training_hours/page/2?selected_year={self.year.id}", response.text)
