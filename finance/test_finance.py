from datetime import date, timedelta
from decimal import Decimal

from django.core import mail
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from budgets.models import Budget, SavingsGoal
from finance.models import Account, Category, LedgerEntry, Transaction, Transfer
from finance.services import create_transaction, create_transfer, reverse_transaction, reverse_transfer
from workspaces.models import Invitation, Membership, Workspace
from workspaces.services import create_personal_workspace

User = get_user_model()


class FinanceLedgerTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="samira", email="samira@example.com", password="A-long-password-2026")
        self.workspace = create_personal_workspace(self.owner)
        self.cash = self.workspace.accounts.get(name="Everyday cash")
        self.bank = Account.objects.create(workspace=self.workspace, name="Main bank", kind=Account.Kind.BANK, opening_balance=Decimal("125.00"))
        self.food = self.workspace.categories.get(name="Groceries")
        self.salary = self.workspace.categories.get(name="Salary")

    def test_income_and_expense_update_account_balance_from_ledger(self):
        create_transaction(workspace=self.workspace, user=self.owner, account=self.cash, category=self.salary, kind="income", amount=Decimal("1600.00"), description="Pay day", occurred_on=date(2026, 10, 2))
        create_transaction(workspace=self.workspace, user=self.owner, account=self.cash, category=self.food, kind="expense", amount=Decimal("65.45"), description="Market", occurred_on=date(2026, 10, 3))
        self.cash.refresh_from_db()
        self.assertEqual(self.cash.balance, Decimal("1534.55"))
        self.assertEqual(LedgerEntry.objects.filter(account=self.cash).count(), 2)

    def test_transfer_is_atomic_and_neutral_to_workspace_total(self):
        transfer = create_transfer(workspace=self.workspace, user=self.owner, source=self.bank, destination=self.cash, amount=Decimal("40.00"), description="Move to cash", occurred_on=date(2026, 10, 4))
        self.bank.refresh_from_db()
        self.cash.refresh_from_db()
        self.assertEqual(self.bank.balance, Decimal("85.00"))
        self.assertEqual(self.cash.balance, Decimal("40.00"))
        self.assertEqual(sum((account.balance for account in self.workspace.accounts.all()), Decimal("0")), Decimal("125.00"))
        self.assertEqual(transfer.ledger_entries.count(), 2)

    def test_finance_objects_cannot_cross_workspace(self):
        other_user = User.objects.create_user(username="arif", email="arif@example.com", password="A-long-password-2026")
        other_workspace = create_personal_workspace(other_user)
        other_account = other_workspace.accounts.get(name="Everyday cash")
        with self.assertRaises(ValidationError):
            create_transaction(workspace=self.workspace, user=self.owner, account=other_account, category=self.food, kind="expense", amount=Decimal("10"), description="Bad scope", occurred_on=date(2026, 10, 5))
        self.assertEqual(Transaction.objects.count(), 0)

    def test_category_kind_must_match_transaction_kind(self):
        with self.assertRaises(ValidationError):
            create_transaction(workspace=self.workspace, user=self.owner, account=self.cash, category=self.food, kind="income", amount=Decimal("10"), description="Wrong category", occurred_on=date(2026, 10, 5))

    def test_financial_service_rejects_non_positive_amount(self):
        with self.assertRaises(ValidationError):
            create_transaction(workspace=self.workspace, user=self.owner, account=self.cash, category=self.food, kind="expense", amount=Decimal("0"), description="Invalid", occurred_on=date(2026, 10, 5))
        with self.assertRaises(ValidationError):
            create_transfer(workspace=self.workspace, user=self.owner, source=self.bank, destination=self.cash, amount=Decimal("-2"), description="Invalid", occurred_on=date(2026, 10, 5))

    def test_reversing_transaction_restores_balance_without_mutating_original(self):
        entry = create_transaction(workspace=self.workspace, user=self.owner, account=self.cash, category=self.food, kind="expense", amount=Decimal("25.00"), description="Lunch", occurred_on=date(2026, 10, 6))
        reversal = reverse_transaction(workspace=self.workspace, user=self.owner, entry=entry, reason="Entered on the wrong day")
        self.cash.refresh_from_db()
        entry.refresh_from_db()
        self.assertEqual(self.cash.balance, Decimal("0.00"))
        self.assertEqual(entry.amount, Decimal("25.00"))
        self.assertEqual(reversal.ledger_entries.get().signed_amount, Decimal("25.00"))
        with self.assertRaises(ValidationError):
            reverse_transaction(workspace=self.workspace, user=self.owner, entry=entry, reason="Duplicate correction")

    def test_reversing_transfer_restores_both_account_balances(self):
        transfer = create_transfer(workspace=self.workspace, user=self.owner, source=self.bank, destination=self.cash, amount=Decimal("40.00"), description="Move to cash", occurred_on=date(2026, 10, 4))
        reverse_transfer(workspace=self.workspace, user=self.owner, transfer=transfer, reason="Transfer entered by mistake")
        self.bank.refresh_from_db()
        self.cash.refresh_from_db()
        self.assertEqual(self.bank.balance, Decimal("125.00"))
        self.assertEqual(self.cash.balance, Decimal("0.00"))
        self.assertEqual(transfer.reversal.ledger_entries.count(), 2)

    def test_reversing_wrong_workspace_or_missing_reason_is_rejected(self):
        entry = create_transaction(workspace=self.workspace, user=self.owner, account=self.cash, category=self.food, kind="expense", amount=Decimal("12.00"), description="Coffee", occurred_on=date(2026, 10, 6))
        other_workspace = Workspace.objects.create(name="Other", created_by=self.owner)
        with self.assertRaises(ValidationError):
            reverse_transaction(workspace=other_workspace, user=self.owner, entry=entry, reason="Wrong workspace")
        with self.assertRaises(ValidationError):
            reverse_transaction(workspace=self.workspace, user=self.owner, entry=entry, reason=" ")

    def test_reversed_entry_is_not_counted_as_monthly_income_or_expense(self):
        entry = create_transaction(workspace=self.workspace, user=self.owner, account=self.cash, category=self.food, kind="expense", amount=Decimal("31.00"), description="Reversed meal", occurred_on=timezone.localdate())
        reverse_transaction(workspace=self.workspace, user=self.owner, entry=entry, reason="Duplicate posting")
        client = Client()
        client.force_login(self.owner)
        response = client.get("/dashboard/")
        self.assertEqual(response.context["expenses"], Decimal("0"))
        self.assertEqual(response.context["balance"], Decimal("125.00"))

    def test_web_reversal_requires_a_reason_and_updates_history_state(self):
        entry = create_transaction(workspace=self.workspace, user=self.owner, account=self.cash, category=self.food, kind="expense", amount=Decimal("31.00"), description="Lunch", occurred_on=timezone.localdate())
        client = Client()
        client.force_login(self.owner)
        no_reason = client.post(f"/transactions/{entry.pk}/reverse/", {"reason": ""})
        self.assertEqual(no_reason.status_code, 302)
        entry.refresh_from_db()
        self.assertFalse(entry.is_reversed)
        response = client.post(f"/transactions/{entry.pk}/reverse/", {"reason": "Duplicate entry", "next": "/transactions/"})
        self.assertEqual(response.status_code, 302)
        entry.refresh_from_db()
        self.assertTrue(entry.is_reversed)


class WorkspaceAccessTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", email="owner@example.com", password="A-long-password-2026")
        self.viewer = User.objects.create_user(username="viewer", email="viewer@example.com", password="A-long-password-2026")
        self.personal = create_personal_workspace(self.owner)
        self.family = Workspace.objects.create(name="Home", kind=Workspace.Kind.FAMILY, created_by=self.owner)
        Membership.objects.create(workspace=self.family, user=self.owner, role=Membership.Role.OWNER)
        self.family_viewer = Membership.objects.create(workspace=self.family, user=self.viewer, role=Membership.Role.VIEWER)
        self.account = Account.objects.create(workspace=self.family, name="Household", kind=Account.Kind.BANK)
        self.category = Category.objects.create(workspace=self.family, name="Dining", kind=Category.Kind.EXPENSE)
        self.client = APIClient()

    def test_api_only_returns_explicitly_authorized_workspace_data(self):
        create_transaction(workspace=self.personal, user=self.owner, account=self.personal.accounts.get(name="Everyday cash"), category=self.personal.categories.get(name="Groceries"), kind="expense", amount=Decimal("12"), description="Private", occurred_on=date(2026, 10, 2))
        self.client.force_authenticate(self.viewer)
        response = self.client.get(f"/api/transactions/?workspace={self.personal.pk}")
        self.assertEqual(response.status_code, 403)
        self.assertNotContains(response, "Private", status_code=403)

    def test_report_api_requires_membership_and_returns_json_for_members(self):
        self.client.force_authenticate(self.viewer)
        allowed = self.client.get(f"/api/reports/summary/?workspace={self.family.pk}&year=2026")
        denied = self.client.get(f"/api/reports/summary/?workspace={self.personal.pk}&year=2026")
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json()["workspace"], self.family.name)
        self.assertEqual(denied.status_code, 403)

    def test_report_api_excludes_reversed_postings(self):
        entry = create_transaction(workspace=self.family, user=self.owner, account=self.account, category=self.category, kind="expense", amount=Decimal("15.00"), description="Wrong meal", occurred_on=date(2026, 10, 12))
        reverse_transaction(workspace=self.family, user=self.owner, entry=entry, reason="Duplicate")
        self.client.force_authenticate(self.viewer)
        response = self.client.get(f"/api/reports/summary/?workspace={self.family.pk}&year=2026")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["monthly_totals"], [])

    def test_viewer_cannot_create_or_update_financial_records(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.post("/api/accounts/?workspace=" + str(self.family.pk), {"name": "Unauthorized", "kind": "cash", "opening_balance": "50.00"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Account.objects.filter(name="Unauthorized").exists())

    def test_member_can_create_transaction_through_api(self):
        self.family_viewer.role = Membership.Role.MEMBER
        self.family_viewer.save(update_fields=["role"])
        self.client.force_authenticate(self.viewer)
        response = self.client.post(f"/api/transactions/?workspace={self.family.pk}", {"account": self.account.pk, "category": self.category.pk, "kind": "expense", "amount": "18.50", "description": "Lunch", "occurred_on": "2026-10-12"})
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["description"], "Lunch")
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("-18.50"))

    def test_member_can_create_and_reverse_transfer_through_api(self):
        destination = Account.objects.create(workspace=self.family, name="Savings", kind=Account.Kind.BANK)
        self.account.opening_balance = Decimal("70.00")
        self.account.save(update_fields=["opening_balance"])
        self.client.force_authenticate(self.owner)
        created = self.client.post(f"/api/transfers/?workspace={self.family.pk}", {"source": self.account.pk, "destination": destination.pk, "amount": "22.00", "description": "Move savings", "occurred_on": "2026-10-14"})
        self.assertEqual(created.status_code, 201, created.data)
        transfer = Transfer.objects.get(workspace=self.family)
        reversed_response = self.client.post(f"/api/transfers/{transfer.pk}/reverse/?workspace={self.family.pk}", {"reason": "Mistaken transfer"})
        self.assertEqual(reversed_response.status_code, 201)
        self.account.refresh_from_db()
        destination.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("70.00"))
        self.assertEqual(destination.balance, Decimal("0.00"))

    def test_member_can_reverse_transaction_through_api_but_viewer_cannot(self):
        transaction_entry = create_transaction(workspace=self.family, user=self.owner, account=self.account, category=self.category, kind="expense", amount=Decimal("8.00"), description="Coffee", occurred_on=date(2026, 10, 12))
        self.client.force_authenticate(self.viewer)
        denied = self.client.post(f"/api/transactions/{transaction_entry.pk}/reverse/?workspace={self.family.pk}", {"reason": "Wrong"})
        self.assertEqual(denied.status_code, 403)
        self.family_viewer.role = Membership.Role.MEMBER
        self.family_viewer.save(update_fields=["role"])
        allowed = self.client.post(f"/api/transactions/{transaction_entry.pk}/reverse/?workspace={self.family.pk}", {"reason": "Wrong entry"})
        self.assertEqual(allowed.status_code, 201)
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("0.00"))

    def test_transaction_filters_pagination_and_csv_use_same_workspace_scope(self):
        for index in range(30):
            create_transaction(workspace=self.family, user=self.owner, account=self.account, category=self.category, kind="expense", amount=Decimal(index + 1), description=f"Meal {index}", occurred_on=date(2026, 10, (index % 28) + 1))
        client = Client()
        client.force_login(self.owner)
        response = client.get(f"/transactions/?type=expense&account={self.account.pk}&category={self.category.pk}&date_from=2026-10-10&min_amount=10")
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(response.context["transactions"]), 25)
        self.assertEqual(response.context["page_obj"].paginator.count, 19)
        reverse_transaction(workspace=self.family, user=self.owner, entry=self.family.transactions.get(description="Meal 0"), reason="Test export marker")
        export = client.get(f"/transactions/export/?category={self.category.pk}")
        self.assertEqual(export.status_code, 200)
        self.assertIn(b"Meal 0", export.content)
        self.assertIn(b"Reversed", export.content)
        second_page = client.get("/transactions/?page=2")
        self.assertEqual(second_page.context["page_obj"].paginator.count, 30)
        self.assertEqual(len(second_page.context["transactions"]), 5)

    def test_pdf_report_is_workspace_scoped_and_returns_pdf(self):
        create_transaction(workspace=self.family, user=self.owner, account=self.account, category=self.category, kind="expense", amount=Decimal("17.25"), description="Household meal", occurred_on=date(2026, 10, 12))
        client = Client()
        client.force_login(self.owner)
        response = client.get("/reports/transactions.pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_user_can_select_between_multiple_family_workspaces(self):
        second = Workspace.objects.create(name="Cabin", kind=Workspace.Kind.FAMILY, created_by=self.owner)
        Membership.objects.create(workspace=second, user=self.owner, role=Membership.Role.OWNER)
        client = Client()
        client.force_login(self.owner)
        response = client.post("/family/", {"action": "select_family", "workspace_id": second.pk})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(client.session["active_workspace_id"], second.pk)
        family_page = client.get("/family/")
        self.assertEqual(family_page.context["family_membership"].workspace, second)

    def test_owner_can_change_role_remove_member_and_transfer_ownership(self):
        client = Client()
        client.force_login(self.owner)
        role_response = client.post("/family/", {"membership_id": self.family_viewer.pk, "action": "role", "role": "member"})
        self.assertEqual(role_response.status_code, 302)
        self.family_viewer.refresh_from_db()
        self.assertEqual(self.family_viewer.role, Membership.Role.MEMBER)
        removable = Membership.objects.create(workspace=self.family, user=User.objects.create_user(username="relative", email="relative@example.com", password="A-long-password-2026"), role=Membership.Role.MEMBER)
        remove_response = client.post("/family/", {"membership_id": removable.pk, "action": "remove_member"})
        self.assertEqual(remove_response.status_code, 302)
        self.assertFalse(Membership.objects.filter(pk=removable.pk).exists())
        transfer_response = client.post("/family/", {"membership_id": self.family_viewer.pk, "action": "transfer_ownership"})
        self.assertEqual(transfer_response.status_code, 302)
        self.family_viewer.refresh_from_db()
        owner_membership = Membership.objects.get(workspace=self.family, user=self.owner)
        self.assertEqual(self.family_viewer.role, Membership.Role.OWNER)
        self.assertEqual(owner_membership.role, Membership.Role.ADMIN)
        self.assertEqual(owner_membership.role, Membership.Role.ADMIN)

    def test_invites_are_emailed_expire_and_can_be_revoked(self):
        client = Client()
        client.force_login(self.owner)
        response = client.post("/family/", {"action": "invite", "email": "newperson@example.com", "role": "member"})
        self.assertEqual(response.status_code, 302)
        invite = Invitation.objects.get(workspace=self.family, email="newperson@example.com")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(str(invite.token), mail.outbox[0].body)
        invite.expires_at = timezone.now() - timedelta(minutes=1)
        invite.save(update_fields=["expires_at"])
        invitee = User.objects.create_user(username="invitee", email=invite.email, password="A-long-password-2026")
        accept_client = Client()
        accept_client.force_login(invitee)
        expired = accept_client.get(f"/family/invite/{invite.token}/")
        self.assertEqual(expired.status_code, 410)
        revoke_response = client.post("/family/", {"action": "revoke_invitation", "invitation_id": invite.pk})
        self.assertEqual(revoke_response.status_code, 302)
        invite.refresh_from_db()
        self.assertIsNotNone(invite.revoked_at)

    def test_invitation_is_bound_to_email_and_joins_the_family(self):
        self.family_viewer.delete()
        invite = Invitation.objects.create(workspace=self.family, email=self.viewer.email, role=Membership.Role.MEMBER, invited_by=self.owner)
        web_client = Client()
        web_client.force_login(self.viewer)
        confirmation = web_client.get(f"/family/invite/{invite.token}/")
        self.assertEqual(confirmation.status_code, 200)
        self.assertFalse(Membership.objects.filter(workspace=self.family, user=self.viewer).exists())
        response = web_client.post(f"/family/invite/{invite.token}/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Membership.objects.filter(workspace=self.family, user=self.viewer, role=Membership.Role.MEMBER).exists())

    def test_budget_and_savings_goal_are_workspace_scoped(self):
        Budget.objects.create(workspace=self.family, category=self.category, name="Dining", monthly_limit=Decimal("300"), month=10, year=2026)
        SavingsGoal.objects.create(workspace=self.family, name="Trip", target_amount=Decimal("500"))
        self.assertEqual(Budget.objects.filter(workspace=self.family).count(), 1)
        self.assertEqual(SavingsGoal.objects.filter(workspace=self.personal).count(), 0)

    def test_dashboard_and_major_pages_render_for_authenticated_user(self):
        client = Client()
        client.force_login(self.owner)
        for url in ("/dashboard/", "/transactions/", "/accounts/", "/categories/", "/budgets/", "/family/"):
            with self.subTest(url=url):
                response = client.get(url)
                self.assertEqual(response.status_code, 200)
                if url == "/dashboard/":
                    self.assertContains(response, "Cash flow")
                    self.assertContains(response, "This month’s budgets")
                    self.assertContains(response, "Savings goals")

    def test_dashboard_shows_current_budget_spending_and_savings_goal_progress(self):
        today = timezone.localdate()
        budget = Budget.objects.create(
            workspace=self.family,
            category=self.category,
            name="Groceries",
            monthly_limit=Decimal("100.00"),
            month=today.month,
            year=today.year,
        )
        SavingsGoal.objects.create(
            workspace=self.family,
            name="Rainy day",
            target_amount=Decimal("200.00"),
            current_amount=Decimal("50.00"),
        )
        create_transaction(
            workspace=self.family,
            user=self.owner,
            account=self.account,
            category=self.category,
            kind="expense",
            amount=Decimal("25.00"),
            description="Market shop",
            occurred_on=today,
        )
        client = Client()
        client.force_login(self.owner)

        response = client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        dashboard_budget = response.context["budgets"][0]
        self.assertEqual(dashboard_budget.pk, budget.pk)
        self.assertEqual(dashboard_budget.spent, Decimal("25.00"))
        self.assertEqual(dashboard_budget.progress_percent, 25)
        self.assertEqual(response.context["goals"][0].progress_percent, 25)
        self.assertContains(response, "Groceries")
        self.assertContains(response, "Rainy day")