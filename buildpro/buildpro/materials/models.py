from django.db import models
from projects.models import Project


class Supplier(models.Model):
    name = models.CharField(max_length=150)
    contact_person = models.CharField(max_length=150, blank=True)
    mobile = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Material(models.Model):
    class MaterialType(models.TextChoices):
        CEMENT = 'CEMENT', 'Cement'
        STEEL = 'STEEL', 'Steel'
        SAND = 'SAND', 'Sand'
        BRICKS = 'BRICKS', 'Bricks'
        JELLY = 'JELLY', 'Jelly'
        TILES = 'TILES', 'Tiles'
        PAINT = 'PAINT', 'Paint'
        PLUMBING = 'PLUMBING', 'Plumbing'
        ELECTRICAL = 'ELECTRICAL', 'Electrical'
        DOORS = 'DOORS', 'Doors'
        WINDOWS = 'WINDOWS', 'Windows'
        OTHERS = 'OTHERS', 'Others'

    name = models.CharField(max_length=100, choices=MaterialType.choices)
    unit = models.CharField(max_length=30, help_text='e.g. bags, tonnes, sq.ft, litres, nos')
    low_stock_threshold = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    current_stock = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    class Meta:
        unique_together = ('name', 'unit')

    def __str__(self):
        return self.get_name_display()

    @property
    def is_low_stock(self):
        return self.current_stock <= self.low_stock_threshold


class MaterialPurchase(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='material_purchases')
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name='purchases')
    supplier = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, blank=True, related_name='purchases')
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    purchase_date = models.DateField()
    invoice_number = models.CharField(max_length=50, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-purchase_date']

    @property
    def total_amount(self):
        return (self.quantity or 0) * (self.unit_price or 0)

    def save(self, *args, **kwargs):
        is_new = self._state.adding
        super().save(*args, **kwargs)
        if is_new:
            self.material.current_stock += self.quantity
            self.material.save(update_fields=['current_stock'])

    def __str__(self):
        return f'{self.material} x {self.quantity} for {self.project.project_code}'
