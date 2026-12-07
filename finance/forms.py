from django import forms

from .models import Account, Category, Transaction


class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = (field.widget.attrs.get("class", "") + " form-control").strip()


class TransactionForm(StyledModelForm):
    class Meta:
        model = Transaction
        fields = ("kind", "account", "category", "amount", "description", "occurred_on")
        widgets = {"occurred_on": forms.DateInput(attrs={"type": "date"}), "amount": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"})}


class AccountForm(StyledModelForm):
    class Meta:
        model = Account
        fields = ("name", "kind", "opening_balance")
        widgets = {"opening_balance": forms.NumberInput(attrs={"step": "0.01"})}


class CategoryForm(StyledModelForm):
    class Meta:
        model = Category
        fields = ("name", "kind", "color")
        widgets = {"color": forms.TextInput(attrs={"type": "color", "class": "form-control form-control-color"})}