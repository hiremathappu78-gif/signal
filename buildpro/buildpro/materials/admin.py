from django.contrib import admin
from .models import Supplier, Material, MaterialPurchase


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name', 'contact_person', 'mobile', 'email')
    search_fields = ('name', 'contact_person', 'mobile')


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ('name', 'unit', 'current_stock', 'low_stock_threshold', 'is_low_stock')
    list_filter = ('name',)


@admin.register(MaterialPurchase)
class MaterialPurchaseAdmin(admin.ModelAdmin):
    list_display = ('project', 'material', 'supplier', 'quantity', 'unit_price', 'total_amount_display', 'purchase_date')
    list_filter = ('material', 'purchase_date')
    search_fields = ('project__project_code', 'project__project_name', 'invoice_number')

    def total_amount_display(self, obj):
        return obj.total_amount
    total_amount_display.short_description = 'Total Amount'
