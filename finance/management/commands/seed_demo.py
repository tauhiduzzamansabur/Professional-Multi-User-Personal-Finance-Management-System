from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from finance.models import Account, Category
from finance.services import create_transaction
from workspaces.services import create_personal_workspace


class Command(BaseCommand):
    help = "Create a demo HisabTrack user, workspace, and sample transactions."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="demo")
        parser.add_argument("--password", default="DemoPass-2026-change-me")

    def handle(self, *args, **options):
        User = get_user_model()
        user, created = User.objects.get_or_create(username=options["username"], defaults={"email": "demo@example.com", "first_name": "Demo"})
        if created:
            user.set_password(options["password"])
            user.save(update_fields=["password"])
        membership = user.workspace_memberships.select_related("workspace").first()
        workspace = membership.workspace if membership else create_personal_workspace(user)
        account, _ = Account.objects.get_or_create(workspace=workspace, name="Everyday cash", defaults={"kind": Account.Kind.CASH})
        today = timezone.localdate()
        samples = [("Salary", "income", "Monthly salary", "4200.00", 1), ("Housing", "expense", "Rent", "1350.00", 3), ("Groceries", "expense", "Weekly groceries", "126.80", 5), ("Transport", "expense", "Transit pass", "58.00", 7), ("Freelance", "income", "Design project", "480.00", 9), ("Utilities", "expense", "Electricity", "92.30", 11)]
        for category_name, kind, description, amount, days_ago in samples:
            category = Category.objects.filter(workspace=workspace, name=category_name, kind=kind).first()
            if category and not workspace.transactions.filter(description=description).exists():
                create_transaction(workspace=workspace, user=user, account=account, category=category, kind=kind, amount=Decimal(amount), description=description, occurred_on=today - timedelta(days=days_ago))
        self.stdout.write(self.style.SUCCESS(f"Demo workspace ready for user '{user.username}'."))