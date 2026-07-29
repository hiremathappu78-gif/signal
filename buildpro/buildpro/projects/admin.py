from django.contrib import admin
from .models import Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('project_code', 'project_name', 'customer', 'status', 'total_sqft', 'rate_per_sqft', 'total_cost_display', 'start_date')
    list_filter = ('status', 'start_date')
    search_fields = ('project_code', 'project_name', 'site_location', 'customer__name')
    readonly_fields = ('project_code',)

    def total_cost_display(self, obj):
        return obj.total_cost
    total_cost_display.short_description = 'Total Cost'
