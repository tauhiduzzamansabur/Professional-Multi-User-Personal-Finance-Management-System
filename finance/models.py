from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from workspaces.models import Workspace


class Account(models.Model):
    class Kind(models.TextChoices):
        CASH = "cash", "Cash"
        BANK = "bank", "Bank"
        WALLET = "wallet", "Mobile wallet"
        CREDIT = "credit", "Credit card"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="accounts")
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.CASH)
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    @property
    def balance(self):
        total = self.ledger_entries.aggregate(total=models.Sum("signed_amount"))["total"]
        return self.opening_balance + (total or Decimal("0.00"))


class Category(models.Model):
    class Kind(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=60)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    color = models.CharField(max_length=7, default="#26826c")
    icon = models.CharField(max_length=24, default="circle")

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=("workspace", "name", "kind"), name="unique_category_in_workspace")]

    def __str__(self):
        return self.name


class Transaction(models.Model):
    class Kind(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="transactions")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="entries")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="transactions")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="transactions")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    description = models.CharField(max_length=180)
    occurred_on = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-occurred_on", "-created_at"]
        indexes = [models.Index(fields=("workspace", "occurred_on")), models.Index(fields=("workspace", "kind", "occurred_on"))]

    @property
    def signed_amount(self):
        return self.amount if self.kind == self.Kind.INCOME else -self.amount
    
    @property
    def is_reversed(self):
        return hasattr(self, "reversal")


class LedgerEntry(models.Model):
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="ledger_entries")
    transaction = models.OneToOneField(Transaction, null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_entry")
    transfer = models.ForeignKey("Transfer", null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_entries")
    reversal = models.ForeignKey("LedgerReversal", null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_entries")
    signed_amount = models.DecimalField(max_digits=14, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)


class Transfer(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="transfers")
    source = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="outgoing_transfers")
    destination = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="incoming_transfers")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    description = models.CharField(max_length=180, blank=True)
    occurred_on = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)


class AuditEvent(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="audit_events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=40)
    object_type = models.CharField(max_length=40)
    object_id = models.PositiveBigIntegerField()
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class LedgerReversal(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="reversals")
    original_transaction = models.OneToOneField(Transaction, null=True, blank=True, on_delete=models.PROTECT, related_name="reversal")
    original_transfer = models.OneToOneField(Transfer, null=True, blank=True, on_delete=models.PROTECT, related_name="reversal")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ledger_reversals")
    reason = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(original_transaction__isnull=False, original_transfer__isnull=True) | models.Q(original_transaction__isnull=True, original_transfer__isnull=False)),
                name="reversal_targets_exactly_one_posting",
            ),
        ]
        ordering = ["-created_at"]