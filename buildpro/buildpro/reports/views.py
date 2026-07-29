import csv
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render

from customers.models import Customer
from projects.models import Project
from materials.models import MaterialPurchase
from expenses.models import Expense
from payments.models import Payment
from labour.models import Attendance


REPORT_CONFIG = {
    'customer': {
        'label': 'Customer Report',
        'queryset': lambda: Customer.objects.all(),
        'headers': ['Code', 'Name', 'Mobile', 'Email', 'Total Project Value', 'Total Paid', 'Balance Due'],
        'row': lambda c: [c.customer_code, c.name, c.mobile, c.email, c.total_project_value, c.total_paid, c.balance_due],
    },
    'project': {
        'label': 'Project Report',
        'queryset': lambda: Project.objects.select_related('customer').all(),
        'headers': ['Code', 'Name', 'Customer', 'Sq.ft', 'Rate/Sqft', 'Total Cost', 'Status'],
        'row': lambda p: [p.project_code, p.project_name, p.customer.name, p.total_sqft, p.rate_per_sqft, p.total_cost, p.get_status_display()],
    },
    'material': {
        'label': 'Material Report',
        'queryset': lambda: MaterialPurchase.objects.select_related('project', 'material', 'supplier').all(),
        'headers': ['Project', 'Material', 'Supplier', 'Quantity', 'Unit Price', 'Total Amount', 'Date'],
        'row': lambda m: [m.project.project_code, m.material.get_name_display(), m.supplier.name if m.supplier else '', m.quantity, m.unit_price, m.total_amount, m.purchase_date],
    },
    'expense': {
        'label': 'Expense Report',
        'queryset': lambda: Expense.objects.select_related('project').all(),
        'headers': ['Project', 'Date', 'Category', 'Description', 'Amount'],
        'row': lambda e: [e.project.project_code, e.date, e.get_category_display(), e.description, e.amount],
    },
    'profit': {
        'label': 'Profit Report',
        'queryset': lambda: Project.objects.all(),
        'headers': ['Project', 'Income', 'Material Cost', 'Labour Cost', 'Other Expenses', 'Net Profit', 'Profit %'],
        'row': lambda p: [p.project_code, p.total_cost, p.material_cost, p.labour_cost, p.other_expenses, p.net_profit, p.profit_percentage],
    },
    'payment': {
        'label': 'Payment Report',
        'queryset': lambda: Payment.objects.select_related('project', 'customer').all(),
        'headers': ['Project', 'Customer', 'Type', 'Mode', 'Amount', 'Date'],
        'row': lambda p: [p.project.project_code, p.customer.name, p.get_payment_type_display(), p.get_mode_display(), p.amount, p.date],
    },
    'labour': {
        'label': 'Labour Report',
        'queryset': lambda: Attendance.objects.select_related('worker', 'project').all(),
        'headers': ['Worker', 'Project', 'Date', 'Status', 'Salary', 'Paid'],
        'row': lambda a: [a.worker.name, a.project.project_code, a.date, a.get_status_display(), a.salary_amount, 'Yes' if a.is_paid else 'No'],
    },
}


@login_required
def report_hub(request):
    return render(request, 'reports/report_hub.html', {'reports': REPORT_CONFIG})


@login_required
def report_view(request, report_key):
    config = REPORT_CONFIG[report_key]
    rows = [config['row'](obj) for obj in config['queryset']()]
    return render(request, 'reports/report_view.html', {
        'label': config['label'], 'headers': config['headers'], 'rows': rows, 'report_key': report_key,
    })


@login_required
def report_export_csv(request, report_key):
    """Exports as CSV, which opens cleanly in Excel — used for both the 'Excel' and 'Print' export options."""
    config = REPORT_CONFIG[report_key]
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{report_key}_report.csv"'
    writer = csv.writer(response)
    writer.writerow(config['headers'])
    for obj in config['queryset']():
        writer.writerow(config['row'](obj))
    return response
