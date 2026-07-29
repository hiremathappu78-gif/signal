from django.db import models
from projects.models import Project


class Worker(models.Model):
    class WorkType(models.TextChoices):
        MASON = 'MASON', 'Mason'
        CARPENTER = 'CARPENTER', 'Carpenter'
        ELECTRICIAN = 'ELECTRICIAN', 'Electrician'
        PLUMBER = 'PLUMBER', 'Plumber'
        PAINTER = 'PAINTER', 'Painter'
        HELPER = 'HELPER', 'Helper'
        SUPERVISOR = 'SUPERVISOR', 'Supervisor'
        OTHER = 'OTHER', 'Other'

    name = models.CharField(max_length=150)
    mobile = models.CharField(max_length=20)
    work_type = models.CharField(max_length=20, choices=WorkType.choices)
    daily_wage = models.DecimalField(max_digits=10, decimal_places=2)
    project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, blank=True, related_name='workers')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.name} ({self.get_work_type_display()})'


class Attendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = 'PRESENT', 'Present'
        HALF_DAY = 'HALF_DAY', 'Half Day'
        ABSENT = 'ABSENT', 'Absent'
        OVERTIME = 'OVERTIME', 'Overtime'

    worker = models.ForeignKey(Worker, on_delete=models.CASCADE, related_name='attendances')
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='attendances')
    date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PRESENT)
    overtime_hours = models.DecimalField(max_digits=4, decimal_places=2, default=0)
    is_paid = models.BooleanField(default=False)

    class Meta:
        unique_together = ('worker', 'date')
        ordering = ['-date']

    @property
    def days_worked(self):
        return {'PRESENT': 1, 'OVERTIME': 1, 'HALF_DAY': 0.5, 'ABSENT': 0}[self.status]

    @property
    def salary_amount(self):
        """Salary is calculated automatically from wage x days worked (+ simple overtime bonus)."""
        from decimal import Decimal
        base = self.worker.daily_wage * Decimal(str(self.days_worked))
        overtime_rate = (self.worker.daily_wage / Decimal('8')) * Decimal('1.5')  # 1.5x hourly rate for OT
        return base + (overtime_rate * self.overtime_hours)

    def __str__(self):
        return f'{self.worker.name} - {self.date} - {self.get_status_display()}'
