from odoo import models, fields


class TrainingTechnique(models.Model):
    _name = "training_technique"
    _description = "Training Technique"

    name = fields.Char(required=True)
    sequence = fields.Integer(string='Sequence', default=10)