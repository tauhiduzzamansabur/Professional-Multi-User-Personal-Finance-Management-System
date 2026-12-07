from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from finance.models import Category
from workspaces.models import Workspace


class Budget(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="budgets")
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL, related_name="budgets")
    name = models.CharField(max_length=100)
    monthly_limit = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    month = models.PositiveSmallIntegerField()
    year = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["year", "month", "name"]
        constraints = [models.UniqueConstraint(fields=("workspace", "category", "month", "year"), name="unique_category_budget_period")]

    def __str__(self):
        return self.name


class SavingsGoal(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="savings_goals")
    name = models.CharField(max_length=100)
    target_amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    current_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    target_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def progress_percent(self):
        if not self.target_amount:
            return 0
        return min(int(self.current_amount / self.target_amount * 100), 100)