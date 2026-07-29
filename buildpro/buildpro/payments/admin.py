from django.contrib import admin
from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('project', 'customer', 'payment_type', 'mode', 'amount', 'date')
    list_filter = ('payment_type', 'mode', 'date')
    search_fields = ('project__project_code', 'customer__name', 'reference_number')
