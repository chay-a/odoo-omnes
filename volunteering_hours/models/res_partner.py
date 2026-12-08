from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    volunteering_time_ids = fields.One2many("volunteering_time", "partner_id", string="Volunteering Times")
    total_volunteering_hours = fields.Float(compute="_compute_total_volunteering_hours")

    @api.depends("volunteering_time_ids.hours")
    def _compute_total_volunteering_hours(self):
        for record in self:
            record.total_volunteering_hours = sum(record.volunteering_time_ids.mapped("hours"))
