import datetime

from odoo import fields, models


class TrainingYear(models.Model):
    _name = "training_year"
    _description = "Training Year"

    name = fields.Char(required=True)
    sequence = fields.Integer(string='Sequence', default=10)

    def _add_current_year(self):
        year = str(datetime.date.today().year)
        if not self.search([('name', '=', year)]):
            self.create([{'name': year}])
