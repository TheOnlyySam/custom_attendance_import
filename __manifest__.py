{
    "name": "Custom Attendance Excel Import",
    "version": "19.0.1.0.0",
    "summary": "Import attendance/payment Excel sheets and calculate employee pay",
    "category": "Accounting",
    "author": "Custom",
    "license": "LGPL-3",
    "depends": ["base", "mail", "account", "accountant", "web"],
    "data": [
        "security/ir.model.access.csv",
        "reports/attendance_reports.xml",
        "views/attendance_location_views.xml",
        "views/attendance_import_batch_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
    "application": True,
}
