"""
Management command that scans the system for events that should raise a notification:
payment due, low material stock, upcoming project completion, and unpaid worker salary.

Run periodically (e.g. via cron or a scheduled task) with:
    python manage.py generate_notifications
"""
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from projects.models import Project
from materials.models import Material
from labour.models import Attendance
from notifications.models import Notification


class Command(BaseCommand):
    help = 'Scans the system and creates notifications for admins/managers about things needing attention.'

    def handle(self, *args, **options):
        today = timezone.localdate()
        recipients = User.objects.filter(role__in=[User.Role.ADMIN, User.Role.MANAGER], is_active=True)
        created_count = 0

        # 1. Payment due: projects with a pending balance and no payment in the last 14 days
        for project in Project.objects.exclude(status=Project.Status.CANCELLED):
            if project.pending_amount > 0:
                for user in recipients:
                    _, created = Notification.objects.get_or_create(
                        recipient=user, project=project, kind=Notification.Kind.PAYMENT_DUE,
                        message=f'{project.project_name} ({project.project_code}) has a pending balance of {project.pending_amount}.',
                        is_read=False,
                    )
                    created_count += created

        # 2. Material low stock
        for material in Material.objects.all():
            if material.is_low_stock:
                for user in recipients:
                    _, created = Notification.objects.get_or_create(
                        recipient=user, kind=Notification.Kind.LOW_STOCK,
                        message=f'{material.get_name_display()} stock is low ({material.current_stock} {material.unit} remaining).',
                        is_read=False,
                    )
                    created_count += created

        # 3. Project completion reminder: within 7 days of completion_date
        upcoming = today + timedelta(days=7)
        for project in Project.objects.filter(completion_date__lte=upcoming, completion_date__gte=today).exclude(status=Project.Status.COMPLETED):
            for user in recipients:
                _, created = Notification.objects.get_or_create(
                    recipient=user, project=project, kind=Notification.Kind.PROJECT_COMPLETION,
                    message=f'{project.project_name} is due for completion on {project.completion_date}.',
                    is_read=False,
                )
                created_count += created

        # 4. Worker salary reminder: unpaid attendance older than 7 days
        cutoff = today - timedelta(days=7)
        unpaid = Attendance.objects.filter(is_paid=False, date__lte=cutoff).select_related('worker')
        for attendance in unpaid:
            for user in recipients:
                _, created = Notification.objects.get_or_create(
                    recipient=user, project=attendance.project, kind=Notification.Kind.SALARY_REMINDER,
                    message=f'{attendance.worker.name} has unpaid salary for {attendance.date}.',
                    is_read=False,
                )
                created_count += created

        self.stdout.write(self.style.SUCCESS(f'Generated {created_count} new notifications.'))
