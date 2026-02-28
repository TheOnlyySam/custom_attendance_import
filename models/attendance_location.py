from odoo import models, fields

class AttendanceLocation(models.Model):
    _name = "attendance.location"
    _description = "Attendance Location"

    name = fields.Char(required=True)
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id.id,
        required=True,
    )
    casual_rate = fields.Float(required=True, default=0.0)
    overtime_extra = fields.Float(string="Overtime Extra", default=0.0)
    active = fields.Boolean(default=True)
