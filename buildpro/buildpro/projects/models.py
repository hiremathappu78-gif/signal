from decimal import Decimal
from django.db import models
from django.urls import reverse
from customers.models import Customer


class Project(models.Model):
    class Status(models.TextChoices):
        PLANNING = 'PLANNING', 'Planning'
        ACTIVE = 'ACTIVE', 'Active'
        ON_HOLD = 'ON_HOLD', 'On Hold'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    project_code = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='projects')
    project_name = models.CharField(max_length=200)
    site_location = models.CharField(max_length=255)
    start_date = models.DateField()
    completion_date = models.DateField(null=True, blank=True)
    total_sqft = models.DecimalField('Total Square Feet', max_digits=10, decimal_places=2)
    rate_per_sqft = models.DecimalField('Price per Sq.ft', max_digits=10, decimal_places=2)
    estimated_budget = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNING)
    gst_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.project_code:
            last = Project.objects.order_by('id').last()
            next_id = (last.id + 1) if last else 1
            self.project_code = f'PRJ-{next_id:05d}'
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('projects:detail', args=[self.pk])

    # --- Automatic cost calculations -------------------------------------------------
    @property
    def total_cost(self):
        """Total Cost = Square Feet x Rate per Sq.ft"""
        return (self.total_sqft or 0) * (self.rate_per_sqft or 0)

    @property
    def gst_amount(self):
        return self.total_cost * (self.gst_percentage / Decimal('100'))

    @property
    def total_cost_with_gst(self):
        return self.total_cost + self.gst_amount

    @property
    def material_cost(self):
        return sum(m.total_amount for m in self.material_purchases.all())

    @property
    def labour_cost(self):
        return sum(a.salary_amount for a in self.attendances.all())

    @property
    def other_expenses(self):
        return sum(e.amount for e in self.expenses.all())

    @property
    def total_spent(self):
        return self.material_cost + self.labour_cost + self.other_expenses

    @property
    def total_received(self):
        return sum(p.amount for p in self.payments.all())

    @property
    def pending_amount(self):
        return self.total_cost - self.total_received

    @property
    def net_profit(self):
        """Project Income - Material Cost - Labour Cost - Expenses = Net Profit"""
        return self.total_cost - self.total_spent

    @property
    def profit_percentage(self):
        if self.total_cost:
            return round((self.net_profit / self.total_cost) * 100, 2)
        return 0

    def __str__(self):
        return f'{self.project_code} - {self.project_name}'
