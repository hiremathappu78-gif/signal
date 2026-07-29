import json
from datetime import date, timedelta
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.db.models import Sum
from django.utils import timezone

from projects.models import Project
from expenses.models import Expense
from payments.models import Payment
from materials.models import MaterialPurchase


@login_required
def home(request):
    today = timezone.localdate()
    projects = Project.objects.all()

    total_projects = projects.count()
    active_projects = projects.filter(status=Project.Status.ACTIVE).count()
    completed_projects = projects.filter(status=Project.Status.COMPLETED).count()

    todays_expenses = Expense.objects.filter(date=today).aggregate(total=Sum('amount'))['total'] or 0
    total_material_cost = sum(m.total_amount for m in MaterialPurchase.objects.all())
    labour_cost = sum(p.labour_cost for p in projects)
    customer_payments = Payment.objects.aggregate(total=Sum('amount'))['total'] or 0

    total_estimated_income = sum(p.total_cost for p in projects)
    outstanding_balance = total_estimated_income - customer_payments
    expected_profit = sum(p.estimated_budget - p.total_spent if p.estimated_budget else 0 for p in projects)
    actual_profit = sum(p.net_profit for p in projects)

    # last 6 months revenue/expense/profit chart data
    months = []
    revenue_series = []
    expense_series = []
    profit_series = []
    cursor = date(today.year, today.month, 1)
    month_points = []
    for i in range(5, -1, -1):
        m = cursor.month - i
        y = cursor.year
        while m <= 0:
            m += 12
            y -= 1
        month_points.append((y, m))

    for (y, m) in month_points:
        months.append(f'{y}-{m:02d}')
        month_payments = Payment.objects.filter(date__year=y, date__month=m).aggregate(total=Sum('amount'))['total'] or 0
        month_expenses = Expense.objects.filter(date__year=y, date__month=m).aggregate(total=Sum('amount'))['total'] or 0
        revenue_series.append(float(month_payments))
        expense_series.append(float(month_expenses))
        profit_series.append(float(month_payments) - float(month_expenses))

    context = {
        'total_projects': total_projects,
        'active_projects': active_projects,
        'completed_projects': completed_projects,
        'todays_expenses': todays_expenses,
        'total_material_cost': total_material_cost,
        'labour_cost': labour_cost,
        'customer_payments': customer_payments,
        'outstanding_balance': outstanding_balance,
        'expected_profit': expected_profit,
        'actual_profit': actual_profit,
        'recent_projects': projects.order_by('-created_at')[:5],
        'chart_months': json.dumps(months),
        'chart_revenue': json.dumps(revenue_series),
        'chart_expense': json.dumps(expense_series),
        'chart_profit': json.dumps(profit_series),
    }
    return render(request, 'dashboard/home.html', context)
