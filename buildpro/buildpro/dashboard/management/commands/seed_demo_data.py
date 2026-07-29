"""
Seeds the database with a small set of realistic demo data so a fresh install
isn't empty: customers, projects, materials, workers, expenses and payments.

Run with: python manage.py seed_demo_data
"""
from datetime import date, timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand

from customers.models import Customer
from projects.models import Project
from materials.models import Supplier, Material, MaterialPurchase
from labour.models import Worker, Attendance
from expenses.models import Expense
from payments.models import Payment


class Command(BaseCommand):
    help = 'Seeds demo data for BuildPro.'

    def handle(self, *args, **options):
        today = date.today()

        customer, _ = Customer.objects.get_or_create(
            name='Rajesh Kumar', mobile='9876543210',
            defaults=dict(email='rajesh@example.com', address='12 MG Road, Bengaluru',
                          site_address='Plot 45, Whitefield, Bengaluru')
        )

        project, created = Project.objects.get_or_create(
            project_name='Rajesh Villa - Whitefield',
            customer=customer,
            defaults=dict(
                site_location='Whitefield, Bengaluru',
                start_date=today - timedelta(days=60),
                completion_date=today + timedelta(days=30),
                total_sqft=Decimal('2400'),
                rate_per_sqft=Decimal('1850'),
                estimated_budget=Decimal('4500000'),
                status=Project.Status.ACTIVE,
                gst_percentage=Decimal('18'),
            )
        )

        supplier, _ = Supplier.objects.get_or_create(
            name='Sri Lakshmi Building Materials',
            defaults=dict(contact_person='Suresh', mobile='9900011122')
        )

        cement, _ = Material.objects.get_or_create(name=Material.MaterialType.CEMENT, unit='bags', defaults=dict(low_stock_threshold=50))
        steel, _ = Material.objects.get_or_create(name=Material.MaterialType.STEEL, unit='kg', defaults=dict(low_stock_threshold=500))

        if created:
            MaterialPurchase.objects.create(project=project, material=cement, supplier=supplier,
                                              quantity=500, unit_price=380, purchase_date=today - timedelta(days=40))
            MaterialPurchase.objects.create(project=project, material=steel, supplier=supplier,
                                              quantity=3000, unit_price=68, purchase_date=today - timedelta(days=35))

            worker = Worker.objects.create(name='Manjunath', mobile='9845012345',
                                             work_type=Worker.WorkType.MASON, daily_wage=850, project=project)
            for i in range(10):
                Attendance.objects.get_or_create(worker=worker, date=today - timedelta(days=i),
                                                   defaults=dict(project=project, status=Attendance.Status.PRESENT))

            Expense.objects.create(project=project, date=today - timedelta(days=10),
                                     category=Expense.Category.TRANSPORT, description='Sand delivery', amount=8500)
            Expense.objects.create(project=project, date=today - timedelta(days=5),
                                     category=Expense.Category.ELECTRICITY, description='Site power', amount=3200)

            Payment.objects.create(project=project, customer=customer, payment_type=Payment.PaymentType.ADVANCE,
                                     mode=Payment.Mode.BANK_TRANSFER, amount=1500000, date=today - timedelta(days=55))
            Payment.objects.create(project=project, customer=customer, payment_type=Payment.PaymentType.INSTALLMENT,
                                     mode=Payment.Mode.UPI, amount=800000, date=today - timedelta(days=20))

        self.stdout.write(self.style.SUCCESS('Demo data seeded.'))
