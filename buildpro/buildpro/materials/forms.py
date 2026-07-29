from django import forms
from .models import Supplier, Material, MaterialPurchase


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ['name', 'contact_person', 'mobile', 'email', 'address']
        widgets = {f: forms.TextInput(attrs={'class': 'form-control'}) for f in ['name', 'contact_person', 'mobile', 'email']}
        widgets['address'] = forms.Textarea(attrs={'class': 'form-control', 'rows': 2})


class MaterialPurchaseForm(forms.ModelForm):
    class Meta:
        model = MaterialPurchase
        fields = ['project', 'material', 'supplier', 'quantity', 'unit_price', 'purchase_date', 'invoice_number', 'notes']
        widgets = {
            'project': forms.Select(attrs={'class': 'form-select'}),
            'material': forms.Select(attrs={'class': 'form-select'}),
            'supplier': forms.Select(attrs={'class': 'form-select'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'unit_price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'purchase_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'invoice_number': forms.TextInput(attrs={'class': 'form-control'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }
