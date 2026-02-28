import base64
import io
from datetime import datetime

from odoo import models, fields, api, _
from odoo.exceptions import UserError

try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None


class AttendanceImportBatch(models.Model):
    _name = "attendance.import.batch"
    _description = "Attendance Import Batch"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(default="New Import", tracking=True)
    report_year = fields.Char(
        string="Report Year",
        default=lambda self: str(fields.Date.context_today(self).year),
        tracking=True,
    )
    location_id = fields.Many2one("attendance.location", required=True, tracking=True)
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id.id,
        required=True,
    )
    casual_rate = fields.Float(required=True, tracking=True)
    overtime_extra = fields.Float(tracking=True)
    file = fields.Binary(string="Excel File", required=True)
    filename = fields.Char()
    line_ids = fields.One2many("attendance.import.line", "batch_id", string="Employees")
    employee_count = fields.Integer(compute="_compute_employee_count")

    @api.depends("line_ids")
    def _compute_employee_count(self):
        for rec in self:
            rec.employee_count = len(rec.line_ids)

    @api.onchange("location_id")
    def _onchange_location_id(self):
        for rec in self:
            if rec.location_id:
                rec.currency_id = rec.location_id.currency_id
                rec.casual_rate = rec.location_id.casual_rate
                rec.overtime_extra = rec.location_id.overtime_extra

    def _normalize_code(self, value):
        if value is None:
            return ""
        text = str(value).strip()
        text = " ".join(text.split())
        return text

    def _normalize_currency_value(self, value):
        value = value or 0.0
        # Rates are entered as 713 => 713,000 IQD in this workflow.
        if 0 < abs(value) < 10000:
            return value * 1000.0
        return value

    def _compute_amount_from_code(self, code):
        """
        Business rules:
        م, ص, اس => casual rate
        ع م => casual rate + overtime extra
        غ => 0
        anything else => 0
        """
        normal_paid_codes = {"م", "ص", "اس"}
        casual_rate = self._normalize_currency_value(self.casual_rate)
        overtime_extra = self._normalize_currency_value(self.overtime_extra)

        if code in normal_paid_codes:
            return casual_rate
        elif code == "ع م":
            return casual_rate + overtime_extra
        elif code == "غ":
            return 0.0
        return 0.0

    def _to_date(self, value):
        if not value:
            return False

        if isinstance(value, datetime):
            return value.date()

        if hasattr(value, "date"):
            return value.date()

        if isinstance(value, str):
            value = value.strip()
            for fmt in ("%d/%m/%Y", "%d/%m/%y", "%m/%d/%Y", "%m/%d/%y"):
                try:
                    return datetime.strptime(value, fmt).date()
                except Exception:
                    continue
        return False

    def action_import_excel(self):
        self.ensure_one()

        if not load_workbook:
            raise UserError(_("openpyxl python library is not installed."))

        if not self.file:
            raise UserError(_("Please upload an Excel file first."))

        file_content = base64.b64decode(self.file)
        workbook = load_workbook(io.BytesIO(file_content), data_only=True)
        sheet = workbook.active

        # Clear old imported lines
        self.line_ids.unlink()

        # Expected columns:
        # A = Serial
        # B = COY number
        # C = Name
        # Date columns start from D
        # Last column = NOTE
        #
        # We will detect NOTE column by header text in row 1 or row 2.
        max_col = sheet.max_column
        max_row = sheet.max_row

        note_col = None
        date_columns = []

        # detect note column + date columns from first 3 rows
        for col in range(1, max_col + 1):
            v1 = sheet.cell(row=1, column=col).value
            v2 = sheet.cell(row=2, column=col).value
            v3 = sheet.cell(row=3, column=col).value

            texts = [str(v).strip().lower() for v in [v1, v2, v3] if v is not None]
            if any("note" == t or "note" in t for t in texts):
                note_col = col

        if not note_col:
            note_col = max_col

        # date headers appear in row 1 in your screenshot
        for col in range(4, note_col):
            raw_date = sheet.cell(row=1, column=col).value
            parsed_date = self._to_date(raw_date)
            if parsed_date:
                date_columns.append((col, parsed_date))

        if not date_columns:
            raise UserError(_("Could not find any valid date columns in row 1."))

        created_count = 0

        # data rows start after headers
        # in screenshot employees start around row 3
        for row in range(3, max_row + 1):
            coy_number = sheet.cell(row=row, column=2).value
            employee_name = sheet.cell(row=row, column=3).value

            if not coy_number and not employee_name:
                continue

            coy_number = str(coy_number).strip() if coy_number else ""
            employee_name = str(employee_name).strip() if employee_name else ""

            if not employee_name:
                continue

            note_val = sheet.cell(row=row, column=note_col).value if note_col else ""
            note_val = str(note_val).strip() if note_val else ""

            line = self.env["attendance.import.line"].create({
                "batch_id": self.id,
                "coy_number": coy_number,
                "employee_name": employee_name,
                "note": note_val,
            })

            day_vals = []
            for col, work_date in date_columns:
                raw_code = sheet.cell(row=row, column=col).value
                code = self._normalize_code(raw_code)

                if not code:
                    continue

                amount = self._compute_amount_from_code(code)

                day_vals.append({
                    "import_line_id": line.id,
                    "work_date": work_date,
                    "code": code,
                    "amount": amount,
                })

            if day_vals:
                self.env["attendance.import.day"].create(day_vals)

            created_count += 1

        self.name = self.filename or self.name or "Imported Batch"

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Import completed"),
                "message": _("Imported %s employees.") % created_count,
                "type": "success",
                "sticky": False,
            }
        }
