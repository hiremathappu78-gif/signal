from django.db import models
from projects.models import Project
from customers.models import Customer


class Payment(models.Model):
    class PaymentType(models.TextChoices):
        ADVANCE = 'ADVANCE', 'Advance Payment'
        INSTALLMENT = 'INSTALLMENT', 'Installment Payment'
        FINAL = 'FINAL', 'Final Payment'

    class Mode(models.TextChoices):
        CASH = 'CASH', 'Cash'
        BANK_TRANSFER = 'BANK_TRANSFER', 'Bank Transfer'
        CHEQUE = 'CHEQUE', 'Cheque'
        UPI = 'UPI', 'UPI'
        OTHER = 'OTHER', 'Other'

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='payments')
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='payments')
    payment_type = models.CharField(max_length=20, choices=PaymentType.choices)
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.BANK_TRANSFER)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateField()
    reference_number = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date']

    def save(self, *args, **kwargs):
        if not self.customer_id:
            self.customer = self.project.customer
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.project.project_code} - {self.get_payment_type_display()} - {self.amount}'
