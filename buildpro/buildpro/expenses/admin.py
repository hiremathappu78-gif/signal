from django.contrib import admin
from .models import Expense


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ('project', 'date', 'category', 'description', 'amount')
    list_filter = ('category', 'date')
    search_fields = ('project__project_code', 'description')
