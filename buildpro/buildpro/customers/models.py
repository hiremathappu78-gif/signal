from django.db import models
from django.urls import reverse


class Customer(models.Model):
    customer_code = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    name = models.CharField(max_length=150)
    mobile = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    id_proof_number = models.CharField('Aadhaar / PAN', max_length=30, blank=True)
    site_address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.customer_code:
            last = Customer.objects.order_by('id').last()
            next_id = (last.id + 1) if last else 1
            self.customer_code = f'CUST-{next_id:05d}'
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('customers:detail', args=[self.pk])

    @property
    def total_paid(self):
        return sum(p.amount for p in self.payments.all())

    @property
    def total_project_value(self):
        return sum(p.total_cost for p in self.projects.all())

    @property
    def balance_due(self):
        return self.total_project_value - self.total_paid

    def __str__(self):
        return f'{self.customer_code} - {self.name}'
