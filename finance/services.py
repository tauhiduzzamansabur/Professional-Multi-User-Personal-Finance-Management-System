from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Account, AuditEvent, Category, LedgerEntry, LedgerReversal, Transaction, Transfer


@transaction.atomic
def ensure_workspace_finance_setup(workspace):
    Account.objects.get_or_create(
        workspace=workspace,
        name="Everyday cash",
        defaults={"kind": Account.Kind.CASH},
    )
    defaults = (
        ("Salary", Category.Kind.INCOME, "#428d6b"),
        ("Freelance", Category.Kind.INCOME, "#7198ad"),
        ("Groceries", Category.Kind.EXPENSE, "#428d6b"),
        ("Housing", Category.Kind.EXPENSE, "#ef987f"),
        ("Transport", Category.Kind.EXPENSE, "#e6b64e"),
        ("Utilities", Category.Kind.EXPENSE, "#7198ad"),
    )
    for name, kind, color in defaults:
        Category.objects.get_or_create(
            workspace=workspace,
            name=name,
            kind=kind,
            defaults={"color": color},
        )


def _validated_amount(value):
    try:
        amount = Decimal(value)
        if not amount.is_finite() or amount <= 0 or amount > Decimal("999999999999.99") or amount != amount.quantize(Decimal("0.01")):
            raise ValidationError("Amount must be positive and fit the workspace's two-decimal currency precision.")
    except (ArithmeticError, TypeError, ValueError) as exc:
        raise ValidationError("Enter a valid monetary amount.") from exc
    return amount


@transaction.atomic
def create_transaction(*, workspace, user, account, category, kind, amount, description, occurred_on):
    amount = _validated_amount(amount)
    if kind not in Transaction.Kind.values:
        raise ValidationError("Choose a supported transaction type.")
    if account.workspace_id != workspace.pk or category.workspace_id != workspace.pk or category.kind != kind:
        raise ValidationError("Account and category must belong to the selected workspace and transaction type.")
    entry = Transaction.objects.create(workspace=workspace, created_by=user, account=account, category=category, kind=kind, amount=amount, description=description, occurred_on=occurred_on)
    signed = amount if kind == Transaction.Kind.INCOME else -amount
    LedgerEntry.objects.create(account=account, transaction=entry, signed_amount=signed)
    AuditEvent.objects.create(workspace=workspace, actor=user, action="transaction.created", object_type="transaction", object_id=entry.pk, details={"amount": str(amount), "kind": kind})
    return entry


@transaction.atomic
def create_transfer(*, workspace, user, source, destination, amount, description, occurred_on):
    amount = _validated_amount(amount)
    if source.workspace_id != workspace.pk or destination.workspace_id != workspace.pk or source.pk == destination.pk:
        raise ValidationError("Choose two different accounts in the selected workspace.")
    transfer = Transfer.objects.create(workspace=workspace, created_by=user, source=source, destination=destination, amount=amount, description=description, occurred_on=occurred_on)
    LedgerEntry.objects.bulk_create([
        LedgerEntry(account=source, transfer=transfer, signed_amount=-amount),
        LedgerEntry(account=destination, transfer=transfer, signed_amount=amount),
    ])
    AuditEvent.objects.create(workspace=workspace, actor=user, action="transfer.created", object_type="transfer", object_id=transfer.pk, details={"amount": str(amount)})
    return transfer


@transaction.atomic
def reverse_transaction(*, workspace, user, entry, reason):
    entry = Transaction.objects.select_for_update().filter(pk=entry.pk, workspace=workspace).first()
    if entry is None:
        raise ValidationError("Transaction does not belong to this workspace.")
    if not reason.strip():
        raise ValidationError("A correction reason is required.")
    if hasattr(entry, "reversal"):
        raise ValidationError("This transaction has already been reversed.")
    original = LedgerEntry.objects.select_for_update().get(transaction=entry)
    reversal = LedgerReversal.objects.create(workspace=workspace, original_transaction=entry, actor=user, reason=reason.strip()[:240])
    LedgerEntry.objects.create(account=original.account, reversal=reversal, signed_amount=-original.signed_amount)
    AuditEvent.objects.create(workspace=workspace, actor=user, action="transaction.reversed", object_type="transaction", object_id=entry.pk, details={"reason": reversal.reason, "reversal_id": reversal.pk})
    return reversal


@transaction.atomic
def reverse_transfer(*, workspace, user, transfer, reason):
    transfer = Transfer.objects.select_for_update().filter(pk=transfer.pk, workspace=workspace).first()
    if transfer is None:
        raise ValidationError("Transfer does not belong to this workspace.")
    if not reason.strip():
        raise ValidationError("A correction reason is required.")
    if hasattr(transfer, "reversal"):
        raise ValidationError("This transfer has already been reversed.")
    original_entries = list(transfer.ledger_entries.select_for_update().order_by("pk"))
    if len(original_entries) != 2:
        raise ValidationError("Transfer ledger is incomplete and cannot be reversed safely.")
    reversal = LedgerReversal.objects.create(workspace=workspace, original_transfer=transfer, actor=user, reason=reason.strip()[:240])
    LedgerEntry.objects.bulk_create([
        LedgerEntry(account=entry.account, reversal=reversal, signed_amount=-entry.signed_amount)
        for entry in original_entries
    ])
    AuditEvent.objects.create(workspace=workspace, actor=user, action="transfer.reversed", object_type="transfer", object_id=transfer.pk, details={"reason": reversal.reason, "reversal_id": reversal.pk})
    return reversal