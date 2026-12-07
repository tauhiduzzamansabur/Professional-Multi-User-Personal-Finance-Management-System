from decimal import Decimal

from rest_framework import serializers

from .models import Account, Category, Transaction


class AccountSerializer(serializers.ModelSerializer):
    balance = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = Account
        fields = ("id", "name", "kind", "opening_balance", "balance", "is_active")


class TransactionSerializer(serializers.ModelSerializer):
    is_reversed = serializers.BooleanField(read_only=True)

    class Meta:
        model = Transaction
        fields = ("id", "account", "category", "kind", "amount", "description", "occurred_on", "created_at", "is_reversed")
        read_only_fields = ("id", "created_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        workspace = self.context.get("workspace")
        if workspace:
            self.fields["account"].queryset = Account.objects.filter(workspace=workspace)
            self.fields["category"].queryset = Category.objects.filter(workspace=workspace)

    def validate(self, attrs):
        workspace = self.context["workspace"]
        if attrs["account"].workspace_id != workspace.pk or attrs["category"].workspace_id != workspace.pk:
            raise serializers.ValidationError("Account and category must belong to the active workspace.")
        if attrs["category"].kind != attrs["kind"]:
            raise serializers.ValidationError({"category": "Category type must match transaction type."})
        return attrs


class TransferSerializer(serializers.Serializer):
    source = serializers.PrimaryKeyRelatedField(queryset=Account.objects.all())
    destination = serializers.PrimaryKeyRelatedField(queryset=Account.objects.all())
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    description = serializers.CharField(required=False, allow_blank=True, max_length=180)
    occurred_on = serializers.DateField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        workspace = self.context.get("workspace")
        if workspace:
            self.fields["source"].queryset = Account.objects.filter(workspace=workspace)
            self.fields["destination"].queryset = Account.objects.filter(workspace=workspace)

    def validate(self, attrs):
        workspace = self.context["workspace"]
        if attrs["source"].workspace_id != workspace.pk or attrs["destination"].workspace_id != workspace.pk:
            raise serializers.ValidationError("Both accounts must belong to the active workspace.")
        if attrs["source"].pk == attrs["destination"].pk:
            raise serializers.ValidationError({"destination": "Choose a different destination account."})
        return attrs