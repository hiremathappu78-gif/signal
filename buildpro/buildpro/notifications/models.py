from django.db import models
from accounts.models import User
from projects.models import Project


class Notification(models.Model):
    class Kind(models.TextChoices):
        PAYMENT_DUE = 'PAYMENT_DUE', 'Payment Due'
        LOW_STOCK = 'LOW_STOCK', 'Material Low Stock'
        PROJECT_COMPLETION = 'PROJECT_COMPLETION', 'Project Completion Reminder'
        SALARY_REMINDER = 'SALARY_REMINDER', 'Worker Salary Reminder'
        GENERAL = 'GENERAL', 'General'

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=True, blank=True, related_name='notifications')
    kind = models.CharField(max_length=30, choices=Kind.choices, default=Kind.GENERAL)
    message = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_kind_display()}: {self.message[:40]}'
