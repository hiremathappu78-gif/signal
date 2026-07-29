from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from .models import Supplier, Material, MaterialPurchase
from .forms import SupplierForm, MaterialPurchaseForm
from accounts.permissions import role_required, SITE_STAFF


@login_required
def material_purchase_list(request):
    purchases = MaterialPurchase.objects.select_related('project', 'material', 'supplier').all()
    return render(request, 'materials/purchase_list.html', {'purchases': purchases})


@role_required(*SITE_STAFF)
def material_purchase_create(request):
    if request.method == 'POST':
        form = MaterialPurchaseForm(request.POST)
        if form.is_valid():
            purchase = form.save()
            messages.success(request, f'Purchase recorded: {purchase.total_amount}')
            return redirect('materials:purchase_list')
    else:
        form = MaterialPurchaseForm()
    return render(request, 'materials/purchase_form.html', {'form': form, 'title': 'Record Material Purchase'})


@login_required
def stock_list(request):
    materials = Material.objects.all()
    return render(request, 'materials/stock_list.html', {'materials': materials})


@role_required(*SITE_STAFF)
def supplier_list(request):
    suppliers = Supplier.objects.all()
    return render(request, 'materials/supplier_list.html', {'suppliers': suppliers})


@role_required(*SITE_STAFF)
def supplier_create(request):
    if request.method == 'POST':
        form = SupplierForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Supplier added.')
            return redirect('materials:supplier_list')
    else:
        form = SupplierForm()
    return render(request, 'materials/supplier_form.html', {'form': form})
