from django.db import models
from accounts.models import User


class GeneratedReport(models.Model):
    """Keeps a history of reports generated/exported from the system."""

    class ReportType(models.TextChoices):
        CUSTOMER = 'CUSTOMER', 'Customer Report'
        PROJECT = 'PROJECT', 'Project Report'
        MATERIAL = 'MATERIAL', 'Material Report'
        EXPENSE = 'EXPENSE', 'Expense Report'
        PROFIT = 'PROFIT', 'Profit Report'
        PAYMENT = 'PAYMENT', 'Payment Report'
        LABOUR = 'LABOUR', 'Labour Report'

    class ExportFormat(models.TextChoices):
        PDF = 'PDF', 'PDF'
        EXCEL = 'EXCEL', 'Excel'
        PRINT = 'PRINT', 'Print'

    report_type = models.CharField(max_length=20, choices=ReportType.choices)
    export_format = models.CharField(max_length=10, choices=ExportFormat.choices, default=ExportFormat.PDF)
    generated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='reports')
    date_from = models.DateField(null=True, blank=True)
    date_to = models.DateField(null=True, blank=True)
    file = models.FileField(upload_to='reports/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_report_type_display()} ({self.export_format}) - {self.created_at:%Y-%m-%d}'
