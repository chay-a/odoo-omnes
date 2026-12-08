import json

from dateutil.relativedelta import relativedelta

from odoo import fields, http
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


class VolunteeringCommon:

    @classmethod
    def _setup_data(cls):
        cls.member = new_test_user(cls.env, login="vh_member", password="vh_member", groups="base.group_portal")
        cls.other = new_test_user(cls.env, login="vh_other", password="vh_other", groups="base.group_portal")
        cls.action = cls.env["volunteering_action"].create({"name": "Stand"})
        cls.place = cls.env["volunteering_place"].create({"name": "Paris"})
        cls.today = fields.Date.today()
        cls.member_time = cls._create_time(cls.member.partner_id, cls.today, 2.0)
        cls.other_time = cls._create_time(cls.other.partner_id, cls.today, 3.0)

    @classmethod
    def _create_time(cls, partner, date, hours):
        return cls.env["volunteering_time"].create({
            "date": date,
            "hours": hours,
            "action_id": cls.action.id,
            "place_id": cls.place.id,
            "partner_id": partner.id,
        })


@tagged("post_install", "-at_install")
class TestVolunteeringHours(VolunteeringCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_data()

    def test_total_hours(self):
        self._create_time(self.member.partner_id, self.today, 1.5)
        partner = self.member.partner_id
        self.assertEqual(partner.total_volunteering_hours, 3.5)
        # computed again from scratch, not added to the previous value
        partner.invalidate_recordset(["total_volunteering_hours"])
        self.assertEqual(partner.total_volunteering_hours, 3.5)

    def test_total_hours_without_entries(self):
        partner = self.env["res.partner"].create({"name": "No volunteering"})
        self.assertEqual(partner.total_volunteering_hours, 0.0)

    def test_portal_user_reads_only_own_entries(self):
        times = self.env["volunteering_time"].with_user(self.member).search([])
        self.assertEqual(times, self.member_time)
        with self.assertRaises(AccessError):
            self.other_time.with_user(self.member).read(["hours"])


@tagged("post_install", "-at_install")
class TestVolunteeringPortal(VolunteeringCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_data()

    def _delete(self, record):
        return self.url_open(
            f"/my/volunteering/delete/{record.id}",
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": {}}),
            headers={"Content-Type": "application/json"},
        )

    def test_cannot_delete_entry_of_another_member(self):
        self.authenticate("vh_member", "vh_member")
        self._delete(self.other_time)
        self.assertTrue(self.other_time.exists())

    def test_cannot_delete_entry_of_a_past_year(self):
        past = self._create_time(self.member.partner_id, self.today - relativedelta(years=1), 1.0)
        self.authenticate("vh_member", "vh_member")
        self._delete(past)
        self.assertTrue(past.exists())

    def test_delete_own_entry(self):
        self.authenticate("vh_member", "vh_member")
        self._delete(self.member_time)
        self.assertFalse(self.member_time.exists())

    def test_create_for_self_only(self):
        self.authenticate("vh_member", "vh_member")
        self.url_open("/my/volunteering/new", data={
            "csrf_token": http.Request.csrf_token(self),
            "date": str(self.today),
            "hours": "4,5",
            "action_id": str(self.action.id),
            "place_id": str(self.place.id),
            "partner_id": str(self.other.partner_id.id),
        })
        created = self.env["volunteering_time"].search([("hours", "=", 4.5)])
        self.assertEqual(created.partner_id, self.member.partner_id)

    def test_page_with_bad_year(self):
        self.authenticate("vh_member", "vh_member")
        response = self.url_open("/my/volunteering?selected_year=abc")
        self.assertEqual(response.status_code, 200)
