from odoo import models, fields


class VolunteeringPlace(models.Model):
    _name = "volunteering_place"
    _description = "Volunteering Place"

    name = fields.Char(required=True)
    sequence = fields.Integer(string='Sequence', default=10)