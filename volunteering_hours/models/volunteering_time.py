from odoo import models, fields
from odoo.api import depends


class VolunteeringTime(models.Model):
    _name = "volunteering_time"
    _description = "Volunteering Time"

    date = fields.Date(string="Date", required=True)
    action_id = fields.Many2one("volunteering_action", string="Action", required=True)
    place_id = fields.Many2one("volunteering_place", string="Place", required=True)
    hours = fields.Float(string="Hours", required=True, help="ex. 2,5 for 2 hours and 30 minutes")
    partner_id = fields.Many2one("res.partner", string="Partner", required=True)