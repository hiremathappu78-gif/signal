from django.contrib import admin
from .models import Worker, Attendance


@admin.register(Worker)
class WorkerAdmin(admin.ModelAdmin):
    list_display = ('name', 'mobile', 'work_type', 'daily_wage', 'project', 'is_active')
    list_filter = ('work_type', 'is_active')
    search_fields = ('name', 'mobile')


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('worker', 'project', 'date', 'status', 'salary_display', 'is_paid')
    list_filter = ('status', 'is_paid', 'date')
    search_fields = ('worker__name', 'project__project_code')

    def salary_display(self, obj):
        return obj.salary_amount
    salary_display.short_description = 'Salary'
