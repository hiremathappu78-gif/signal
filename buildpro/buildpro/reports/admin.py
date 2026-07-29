from django.contrib import admin
from .models import GeneratedReport


@admin.register(GeneratedReport)
class GeneratedReportAdmin(admin.ModelAdmin):
    list_display = ('report_type', 'export_format', 'generated_by', 'date_from', 'date_to', 'created_at')
    list_filter = ('report_type', 'export_format')
