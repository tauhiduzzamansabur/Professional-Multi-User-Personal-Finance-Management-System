import csv
from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date
from django.utils import timezone

from budgets.models import Budget, SavingsGoal
from workspaces.models import Membership, Workspace
from .forms import AccountForm, CategoryForm, TransactionForm
from .models import Account, Category, Transaction, Transfer
from .services import create_transaction, create_transfer, ensure_workspace_finance_setup, reverse_transaction


def _workspace(request):
    membership = Membership.objects.filter(user=request.user, workspace_id=request.session.get("active_workspace_id")).select_related("workspace").first()
    if membership is None:
        membership = Membership.objects.filter(user=request.user).select_related("workspace").order_by("workspace__kind").first()
    return membership


def _can_edit(membership):
    return membership and membership.can_edit_finances


@login_required
def dashboard(request):
    membership = _workspace(request)
    if membership is None:
        from workspaces.services import create_personal_workspace
        workspace = create_personal_workspace(request.user)
        request.session["active_workspace_id"] = workspace.pk
        return redirect("dashboard")
    workspace = membership.workspace
    now = timezone.localdate()
    month_start = now.replace(day=1)
    transactions = Transaction.objects.filter(workspace=workspace)
    month_entries = transactions.filter(occurred_on__gte=month_start, occurred_on__lte=now, reversal__isnull=True)
    income = month_entries.filter(kind=Transaction.Kind.INCOME).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    expenses = month_entries.filter(kind=Transaction.Kind.EXPENSE).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    accounts = Account.objects.filter(workspace=workspace, is_active=True)
    balance = sum((account.balance for account in accounts), Decimal("0"))
    month_labels, income_data, expense_data = [], [], []
    for offset in range(5, -1, -1):
        month_index = now.month - offset
        year = now.year
        while month_index <= 0:
            month_index += 12
            year -= 1
        from calendar import monthrange
        start = date(year, month_index, 1)
        end = date(year, month_index, monthrange(year, month_index)[1])
        amounts = transactions.filter(occurred_on__range=(start, end), reversal__isnull=True).values("kind").annotate(total=Sum("amount"))
        totals = {row["kind"]: float(row["total"] or 0) for row in amounts}
        month_labels.append(start.strftime("%b"))
        income_data.append(totals.get("income", 0))
        expense_data.append(totals.get("expense", 0))
    categories = Category.objects.filter(workspace=workspace, kind=Category.Kind.EXPENSE)
    spending = [{"name": category.name, "total": float(month_entries.filter(category=category, kind="expense").aggregate(total=Sum("amount"))["total"] or 0), "color": category.color} for category in categories]
    spending = sorted([item for item in spending if item["total"]], key=lambda item: item["total"], reverse=True)[:5]
    budgets = Budget.objects.filter(workspace=workspace, month=now.month, year=now.year).select_related("category")[:4]
    for budget in budgets:
        budget.spent = month_entries.filter(
            kind=Transaction.Kind.EXPENSE,
            **({"category": budget.category} if budget.category_id else {}),
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
        budget.progress_percent = min(int(budget.spent / budget.monthly_limit * 100), 100)
    goals = SavingsGoal.objects.filter(workspace=workspace).order_by("target_date")[:3]
    context = {"workspace": workspace, "balance": balance, "income": income, "expenses": expenses, "savings": income - expenses, "recent_transactions": transactions.select_related("account", "category", "created_by")[:7], "accounts": accounts, "month_labels": month_labels, "income_data": income_data, "expense_data": expense_data, "spending_data": spending, "budgets": budgets, "goals": goals, "transaction_count": month_entries.count()}
    return render(request, "finance/dashboard.html", context)


@login_required
def transactions(request):
    membership = _workspace(request)
    if not membership:
        return redirect("dashboard")
    workspace = membership.workspace
    ensure_workspace_finance_setup(workspace)
    form = TransactionForm(request.POST or None)
    form.fields["account"].queryset = Account.objects.filter(workspace=workspace, is_active=True)
    form.fields["category"].queryset = Category.objects.filter(workspace=workspace)
    if request.method == "POST" and _can_edit(membership) and form.is_valid():
        try:
            create_transaction(workspace=workspace, user=request.user, **form.cleaned_data)
            messages.success(request, "Transaction added to your ledger.")
            return redirect("transactions")
        except ValidationError as exc:
            form.add_error(None, exc)
    queryset = _filtered_transactions(request, workspace)
    page_obj = Paginator(queryset, 25).get_page(request.GET.get("page"))
    return render(request, "finance/transaction_list.html", {"transactions": page_obj.object_list, "page_obj": page_obj, "form": form, "can_edit": _can_edit(membership), "active_type": request.GET.get("type", ""), "search": request.GET.get("q", "").strip(), "filter_values": request.GET, "filter_accounts": Account.objects.filter(workspace=workspace, is_active=True), "filter_categories": Category.objects.filter(workspace=workspace)})


@login_required
def transaction_delete(request, transaction_id):
    membership = _workspace(request)
    entry = get_object_or_404(Transaction, pk=transaction_id, workspace=membership.workspace)
    if request.method == "POST" and _can_edit(membership):
        messages.error(request, "Posted transactions are retained in the audit ledger. Reversal workflow is required to correct one.")
    return redirect("transactions")


@login_required
def transaction_reverse(request, transaction_id):
    membership = _workspace(request)
    if not membership:
        return redirect("dashboard")
    entry = get_object_or_404(Transaction, pk=transaction_id, workspace=membership.workspace)
    if request.method == "POST" and _can_edit(membership):
        try:
            reverse_transaction(workspace=membership.workspace, user=request.user, entry=entry, reason=request.POST.get("reason", ""))
            messages.success(request, "A reversing ledger entry was recorded. The original transaction remains in history.")
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
    return redirect(request.POST.get("next") or "transactions")


@login_required
def transfer_reverse(request, transfer_id):
    membership = _workspace(request)
    if not membership:
        return redirect("dashboard")
    entry = get_object_or_404(Transfer, pk=transfer_id, workspace=membership.workspace)
    if request.method == "POST" and _can_edit(membership):
        try:
            from .services import reverse_transfer
            reverse_transfer(workspace=membership.workspace, user=request.user, transfer=entry, reason=request.POST.get("reason", ""))
            messages.success(request, "A reversing pair was recorded for this transfer.")
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
    return redirect("accounts")


@login_required
def accounts(request):
    membership = _workspace(request)
    if not membership:
        return redirect("dashboard")
    form = AccountForm(request.POST or None)
    if request.method == "POST" and _can_edit(membership) and form.is_valid():
        account = form.save(commit=False)
        account.workspace = membership.workspace
        account.save()
        messages.success(request, "Account created.")
        return redirect("accounts")
    rows = Account.objects.filter(workspace=membership.workspace, is_active=True)
    transfers = Transfer.objects.filter(workspace=membership.workspace).select_related("source", "destination", "created_by", "reversal")[:20]
    return render(request, "finance/account_list.html", {"accounts": rows, "transfers": transfers, "form": form, "can_edit": _can_edit(membership)})


@login_required
def categories(request):
    membership = _workspace(request)
    if membership:
        ensure_workspace_finance_setup(membership.workspace)
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and _can_edit(membership) and form.is_valid():
        category = form.save(commit=False)
        category.workspace = membership.workspace
        category.save()
        messages.success(request, "Category created.")
        return redirect("categories")
    rows = Category.objects.filter(workspace=membership.workspace) if membership else []
    return render(request, "finance/categories.html", {"categories": rows, "form": form, "can_edit": _can_edit(membership)})


@login_required
def transfer(request):
    membership = _workspace(request)
    if not membership:
        return redirect("dashboard")
    workspace = membership.workspace
    accounts_qs = Account.objects.filter(workspace=workspace, is_active=True)
    if request.method == "POST" and _can_edit(membership):
        try:
            create_transfer(workspace=workspace, user=request.user, source=get_object_or_404(accounts_qs, pk=request.POST.get("source")), destination=get_object_or_404(accounts_qs, pk=request.POST.get("destination")), amount=Decimal(request.POST.get("amount", "0")), description=request.POST.get("description", "")[:180], occurred_on=request.POST.get("occurred_on") or timezone.localdate())
            messages.success(request, "Transfer recorded between accounts.")
            return redirect("accounts")
        except (ValidationError, ValueError):
            messages.error(request, "Please check the account selection and amount.")
    return render(request, "finance/transfer.html", {"accounts": accounts_qs})


@login_required
def export_transactions(request):
    membership = _workspace(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="hisabtrack-transactions.csv"'
    writer = csv.writer(response)
    writer.writerow(["Date", "Type", "Description", "Category", "Account", "Amount", "Reversed"])
    if membership:
        for row in _filtered_transactions(request, membership.workspace).select_related("category", "account"):
            writer.writerow([row.occurred_on, row.kind, row.description, row.category.name, row.account.name, row.amount, "Yes" if row.is_reversed else "No"])
    return response


def _filtered_transactions(request, workspace):
    queryset = Transaction.objects.filter(workspace=workspace).select_related("account", "category", "created_by", "reversal")
    kind = request.GET.get("type", "")
    if kind in Transaction.Kind.values:
        queryset = queryset.filter(kind=kind)
    search = request.GET.get("q", "").strip()
    if search:
        queryset = queryset.filter(Q(description__icontains=search) | Q(category__name__icontains=search) | Q(account__name__icontains=search))
    for parameter, lookup in (("date_from", "occurred_on__gte"), ("date_to", "occurred_on__lte")):
        parsed = parse_date(request.GET.get(parameter, ""))
        if parsed:
            queryset = queryset.filter(**{lookup: parsed})
    for parameter, lookup, model in (("account", "account_id", Account), ("category", "category_id", Category)):
        value = request.GET.get(parameter, "")
        if value.isdigit() and model.objects.filter(workspace=workspace, pk=int(value)).exists():
            queryset = queryset.filter(**{lookup: int(value)})
    for parameter, lookup in (("min_amount", "amount__gte"), ("max_amount", "amount__lte")):
        try:
            amount = Decimal(request.GET.get(parameter, ""))
            if amount >= 0:
                queryset = queryset.filter(**{lookup: amount})
        except (InvalidOperation, ValueError):
            pass
    return queryset.order_by("-occurred_on", "-created_at")