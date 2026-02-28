from odoo import models, fields, api

class AttendanceImportLine(models.Model):
    _name = "attendance.import.line"
    _description = "Attendance Import Employee Line"
    _order = "id"

    batch_id = fields.Many2one("attendance.import.batch", required=True, ondelete="cascade")
    currency_id = fields.Many2one(
        "res.currency",
        related="batch_id.currency_id",
        store=True,
        readonly=True,
    )
    coy_number = fields.Char(string="COY Number")
    employee_name = fields.Char(string="Employee Name", required=True)
    note = fields.Text()
    total_pay = fields.Float(compute="_compute_total_pay", store=True)
    day_line_ids = fields.One2many("attendance.import.day", "import_line_id", string="Daily Entries")
    social_security_rate = fields.Float(default=5.0, string="Social Security %")
    tax_rate = fields.Float(default=8.0, string="Tax %")
    social_security_amount = fields.Float(compute="_compute_amount_breakdown", store=True)
    tax_amount = fields.Float(compute="_compute_amount_breakdown", store=True)
    advance_deduction = fields.Float(string="Advance Deduction")
    loan_deduction = fields.Float(string="Loan Deduction")
    other_deduction = fields.Float(string="Other Deduction")
    other_deduction_note = fields.Char(string="Other Deduction Note")
    total_deductions = fields.Float(compute="_compute_amount_breakdown", store=True)
    net_pay = fields.Float(compute="_compute_amount_breakdown", store=True)

    @api.depends("day_line_ids.amount")
    def _compute_total_pay(self):
        for rec in self:
            rec.total_pay = sum(rec._normalize_currency_value(amount) for amount in rec.day_line_ids.mapped("amount"))

    @api.depends(
        "total_pay",
        "social_security_rate",
        "tax_rate",
        "advance_deduction",
        "loan_deduction",
        "other_deduction",
    )
    def _compute_amount_breakdown(self):
        for rec in self:
            gross_pay = rec._normalize_currency_value(rec.total_pay)
            advance_deduction = rec._normalize_currency_value(rec.advance_deduction)
            loan_deduction = rec._normalize_currency_value(rec.loan_deduction)
            other_deduction = rec._normalize_currency_value(rec.other_deduction)

            # Social security is shown on the form but paid by the company.
            rec.social_security_amount = gross_pay * (rec.social_security_rate / 100.0)
            rec.tax_amount = gross_pay * (rec.tax_rate / 100.0)
            rec.total_deductions = rec.tax_amount + advance_deduction + loan_deduction + other_deduction
            rec.net_pay = gross_pay - rec.total_deductions

    def _normalize_currency_value(self, value):
        value = value or 0.0
        if 0 < abs(value) < 10000:
            return value * 1000.0
        return value

    def format_iqd(self, value):
        self.ensure_one()
        return "{:,.2f}".format(self._normalize_currency_value(value))

    def _get_period_date(self):
        self.ensure_one()
        dates = self.day_line_ids.mapped("work_date")
        return min(dates) if dates else False

    def get_report_month_year(self):
        self.ensure_one()
        period_date = self._get_period_date()
        if not period_date:
            return ""
        return "%02d/%s" % (period_date.month, self.get_report_year())

    def get_report_year(self):
        self.ensure_one()
        if self.batch_id.report_year:
            return self.batch_id.report_year
        period_date = self._get_period_date()
        return str(period_date.year) if period_date else ""

    def get_report_month_name_ar(self):
        self.ensure_one()
        period_date = self._get_period_date()
        month_names = {
            1: "كانون الثاني",
            2: "شباط",
            3: "آذار",
            4: "نيسان",
            5: "أيار",
            6: "حزيران",
            7: "تموز",
            8: "آب",
            9: "أيلول",
            10: "تشرين الأول",
            11: "تشرين الثاني",
            12: "كانون الأول",
        }
        if not period_date:
            return ""
        return month_names.get(period_date.month, "")

    def action_print_salary_receipt(self):
        self.ensure_one()
        return self.env.ref("custom_attendance_import.action_report_attendance_salary_receipt").report_action(self)

    def action_print_performance_receipt(self):
        self.ensure_one()
        return self.env.ref("custom_attendance_import.action_report_attendance_performance_receipt").report_action(self)


class AttendanceImportDay(models.Model):
    _name = "attendance.import.day"
    _description = "Attendance Import Day Line"
    _order = "work_date"

    import_line_id = fields.Many2one("attendance.import.line", required=True, ondelete="cascade")
    currency_id = fields.Many2one(
        "res.currency",
        related="import_line_id.currency_id",
        store=True,
        readonly=True,
    )
    work_date = fields.Date(required=True)
    code = fields.Char(required=True)
    amount = fields.Float()
