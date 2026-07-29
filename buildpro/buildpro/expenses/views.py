from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from .models import Expense
from .forms import ExpenseForm
from accounts.permissions import role_required, FINANCE


@login_required
def expense_list(request):
    category = request.GET.get('category', '')
    expenses = Expense.objects.select_related('project').all()
    if category:
        expenses = expenses.filter(category=category)
    return render(request, 'expenses/expense_list.html', {
        'expenses': expenses, 'category': category, 'category_choices': Expense.Category.choices,
    })


@role_required(*FINANCE)
def expense_create(request):
    if request.method == 'POST':
        form = ExpenseForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, 'Expense recorded.')
            return redirect('expenses:list')
    else:
        form = ExpenseForm()
    return render(request, 'expenses/expense_form.html', {'form': form, 'title': 'Add Expense'})


@role_required(*FINANCE)
def expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk)
    if request.method == 'POST':
        expense.delete()
        messages.success(request, 'Expense deleted.')
        return redirect('expenses:list')
    return render(request, 'expenses/expense_confirm_delete.html', {'expense': expense})
