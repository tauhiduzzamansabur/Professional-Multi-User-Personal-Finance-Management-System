from django.db import transaction

from .models import Membership, Workspace


@transaction.atomic
def create_personal_workspace(user):
    workspace = Workspace.objects.create(name=f"{user.first_name or user.username}'s space", created_by=user, currency=user.preferred_currency)
    Membership.objects.create(workspace=workspace, user=user, role=Membership.Role.OWNER)
    from finance.models import Account, Category
    Account.objects.create(workspace=workspace, name="Everyday cash", kind=Account.Kind.CASH)
    Category.objects.bulk_create([
        Category(workspace=workspace, name="Salary", kind=Category.Kind.INCOME, color="#428d6b"),
        Category(workspace=workspace, name="Freelance", kind=Category.Kind.INCOME, color="#7198ad"),
        Category(workspace=workspace, name="Groceries", kind=Category.Kind.EXPENSE, color="#428d6b"),
        Category(workspace=workspace, name="Housing", kind=Category.Kind.EXPENSE, color="#ef987f"),
        Category(workspace=workspace, name="Transport", kind=Category.Kind.EXPENSE, color="#e6b64e"),
        Category(workspace=workspace, name="Utilities", kind=Category.Kind.EXPENSE, color="#7198ad"),
    ])
    return workspace