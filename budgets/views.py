from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from finance.models import Category, Transaction
from workspaces.models import Membership
from .models import Budget, SavingsGoal


@login_required
def budgets(request):
    membership = Membership.objects.filter(user=request.user, workspace_id=request.session.get("active_workspace_id")).select_related("workspace").first()
    if membership is None:
        membership = Membership.objects.filter(user=request.user).select_related("workspace").first()
    if membership is None:
        return redirect("dashboard")
    workspace = membership.workspace
    today = timezone.localdate()
    if request.method == "POST" and membership.can_edit_finances:
        action = request.POST.get("action")
        try:
            if action == "budget":
                category_id = request.POST.get("category") or None
                category = Category.objects.filter(workspace=workspace, pk=category_id, kind="expense").first() if category_id else None
                Budget.objects.update_or_create(workspace=workspace, category=category, month=today.month, year=today.year, defaults={"name": category.name if category else "Monthly spending", "monthly_limit": request.POST.get("monthly_limit")})
                messages.success(request, "Monthly budget saved.")
            elif action == "goal":
                SavingsGoal.objects.create(workspace=workspace, name=request.POST.get("name", "Savings goal")[:100], target_amount=request.POST.get("target_amount"), target_date=request.POST.get("target_date") or None)
                messages.success(request, "Savings goal created.")
        except (ValueError, TypeError):
            messages.error(request, "Enter valid amounts and dates.")
        return redirect("budgets")
    rows = Budget.objects.filter(workspace=workspace, month=today.month, year=today.year).select_related("category")
    for budget in rows:
        spent = Transaction.objects.filter(workspace=workspace, kind="expense", occurred_on__year=today.year, occurred_on__month=today.month, reversal__isnull=True)
        if budget.category_id:
            spent = spent.filter(category_id=budget.category_id)
        from django.db.models import Sum
        budget.spent = spent.aggregate(total=Sum("amount"))["total"] or 0
        budget.progress_percent = min(int(budget.spent / budget.monthly_limit * 100), 100) if budget.monthly_limit else 0
    return render(request, "budgets/budgets.html", {"budgets": rows, "goals": SavingsGoal.objects.filter(workspace=workspace), "categories": Category.objects.filter(workspace=workspace, kind="expense"), "can_edit": membership.can_edit_finances})