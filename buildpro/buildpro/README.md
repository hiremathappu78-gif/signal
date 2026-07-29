# BuildPro — Construction Management System

A Django-based ERP for a residential/commercial construction contractor billing on a
**Sq.ft** basis. Tracks customers, projects, materials, labour, expenses, payments,
profit, and generates reports — with role-based access for Admin, Manager, Site Engineer,
and Accountant.

This package is a working **project scaffold**: models, admin, auth, role-based
permissions, CRUD views, dashboard with charts, and CSV/print report exports are all
implemented and tested end-to-end. It's meant as the foundation you build on, not a
finished commercial product — see "What's stubbed / next steps" below.

## Quick start

```bash
# 1. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Apply migrations (uses SQLite by default — zero config)
python manage.py migrate

# 4. Create your own admin login
python manage.py createsuperuser

# 5. (Optional) Load a small demo project so the UI isn't empty
python manage.py seed_demo_data

# 6. Run the dev server
python manage.py runserver
```

Visit `http://127.0.0.1:8000/` — you'll be redirected to the login page.
Django admin is at `http://127.0.0.1:8000/admin/`.

A demo admin account is included for convenience if you don't create your own:
- **Username:** `admin`
- **Password:** `BuildPro@123`
- **⚠️ Change this password immediately** (`python manage.py changepassword admin`) —
  it's here only so you can log in on first run.

## Switching to MySQL

The project defaults to SQLite for zero-config local development, as specified.
To use MySQL in production, set environment variables before running:

```bash
export DB_ENGINE=mysql
export DB_NAME=buildpro
export DB_USER=root
export DB_PASSWORD=yourpassword
export DB_HOST=localhost
export DB_PORT=3306
```

You'll also need the MySQL client library installed at the OS level
(`libmysqlclient-dev` on Debian/Ubuntu, `mysql-client` on macOS via Homebrew) for
`mysqlclient` to build.

## Project structure

```
buildpro_project/   # Django settings, root urls
accounts/            # Custom User model (roles), auth, user management, audit log
customers/           # Customer CRUD
projects/            # Project CRUD, automatic cost/profit calculations
materials/            # Suppliers, materials, purchases, stock levels
labour/               # Workers, attendance, automatic salary calculation
expenses/             # Categorized project expenses
payments/             # Customer payments (advance/installment/final)
reports/              # 7 report types with CSV export + print view
notifications/        # In-app notifications + generate_notifications management command
dashboard/            # Home dashboard with stat cards + Chart.js graphs
templates/            # All HTML templates (Bootstrap 5, blue/orange theme, dark mode)
static/css/           # Custom theme CSS
```

## Roles & permissions

Defined on the custom `User` model (`accounts/models.py`) via a `role` field:

| Role | Can do |
|---|---|
| Admin | Everything, incl. user management and audit log |
| Manager | Create/edit customers, projects; everything Accountant/Site Engineer can |
| Accountant | Record expenses and payments |
| Site Engineer | Record material purchases, manage workers/attendance |
| Customer | Read-only (intended for a future customer-facing portal) |

Permission checks live in `accounts/permissions.py` (`role_required` decorator).

## Automatic calculations

- **Project total cost** = `total_sqft × rate_per_sqft` (`Project.total_cost`)
- **Worker salary** = `daily_wage × days_worked` + overtime bonus (`Attendance.salary_amount`)
- **Net profit** = `project income − material cost − labour cost − other expenses`
  (`Project.net_profit`, `Project.profit_percentage`)
- **GST** = `total_cost × gst_percentage / 100` (`Project.gst_amount`)

## Automatic notifications

Run periodically (e.g. via cron, Celery beat, or a scheduled task) to raise
in-app notifications for payment-due projects, low material stock, upcoming
project completions, and unpaid worker salaries:

```bash
python manage.py generate_notifications
```

## Reports

Seven report types (Customer, Project, Material, Expense, Profit, Payment, Labour)
are available at `/reports/`. Each can be viewed on-screen, exported as CSV
(opens cleanly in Excel), or printed to PDF via the browser's print dialog.

## What's stubbed / next steps

This scaffold focuses on the core data model, calculations, and CRUD flows. The
following items from the original spec are **not yet implemented** and are natural
next additions:
- PDF generation for invoices/quotations (currently: browser print-to-PDF only)
- QR codes for project details
- SMS/email delivery of reminders (notifications are in-app only for now)
- Digital signatures, site progress photo galleries, document uploads
- A dedicated read-only customer portal (the `CUSTOMER` role exists but has no views yet)
- Automated tests

## Security notes before deploying

- Set a real `DJANGO_SECRET_KEY` environment variable (don't use the placeholder in `settings.py`).
- Set `DJANGO_DEBUG=False` and a proper `DJANGO_ALLOWED_HOSTS`.
- Change or remove the demo `admin` account.
- Put `MEDIA_ROOT`/static files behind a real web server or CDN in production.
