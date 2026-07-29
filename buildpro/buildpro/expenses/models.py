from django.db import models
from projects.models import Project


class Expense(models.Model):
    class Category(models.TextChoices):
        MATERIAL = 'MATERIAL', 'Material'
        LABOUR = 'LABOUR', 'Labour'
        TRANSPORT = 'TRANSPORT', 'Transport'
        MACHINERY = 'MACHINERY', 'Machinery'
        ELECTRICITY = 'ELECTRICITY', 'Electricity'
        WATER = 'WATER', 'Water'
        MISC = 'MISC', 'Miscellaneous'

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='expenses')
    date = models.DateField()
    category = models.CharField(max_length=20, choices=Category.choices)
    description = models.CharField(max_length=255, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    receipt = models.FileField(upload_to='expense_receipts/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return f'{self.project.project_code} - {self.get_category_display()} - {self.amount}'
