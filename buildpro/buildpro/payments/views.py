from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from .models import Payment
from .forms import PaymentForm
from accounts.permissions import role_required, FINANCE


@login_required
def payment_list(request):
    payments = Payment.objects.select_related('project', 'customer').all()
    return render(request, 'payments/payment_list.html', {'payments': payments})


@role_required(*FINANCE)
def payment_create(request):
    if request.method == 'POST':
        form = PaymentForm(request.POST)
        if form.is_valid():
            payment = form.save(commit=False)
            payment.customer = payment.project.customer
            payment.save()
            messages.success(request, f'Payment of {payment.amount} recorded.')
            return redirect('payments:list')
    else:
        form = PaymentForm()
    return render(request, 'payments/payment_form.html', {'form': form, 'title': 'Record Payment'})
