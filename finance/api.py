from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from workspaces.models import Membership
from .models import Account, Transaction, Transfer
from .serializers import AccountSerializer, TransactionSerializer, TransferSerializer
from .services import create_transaction, create_transfer, reverse_transaction, reverse_transfer


class WorkspaceViewSetMixin:
    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["workspace"] = self.get_membership().workspace
        return context

    def get_membership(self):
        workspace_id = self.request.query_params.get("workspace")
        memberships = Membership.objects.filter(user=self.request.user).select_related("workspace")
        membership = memberships.filter(workspace_id=workspace_id).first() if workspace_id else memberships.order_by("workspace__kind").first()
        if membership is None:
            raise PermissionDenied("No access to this workspace.")
        return membership

    def get_queryset(self):
        return super().get_queryset().filter(workspace=self.get_membership().workspace)

    def perform_create(self, serializer):
        membership = self.get_membership()
        if not membership.can_edit_finances:
            raise PermissionDenied("Viewer access is read-only.")
        if isinstance(serializer, TransactionSerializer):
            try:
                serializer.instance = create_transaction(workspace=membership.workspace, user=self.request.user, **serializer.validated_data)
            except DjangoValidationError as exc:
                raise ValidationError(str(exc)) from exc
        else:
            serializer.save(workspace=membership.workspace)

    def perform_update(self, serializer):
        if not self.get_membership().can_edit_finances:
            raise PermissionDenied("Viewer access is read-only.")
        serializer.save()


class AccountViewSet(WorkspaceViewSetMixin, viewsets.ModelViewSet):
    serializer_class = AccountSerializer
    queryset = Account.objects.all()
    http_method_names = ["get", "post", "head", "options"]


class TransactionViewSet(WorkspaceViewSetMixin, viewsets.ModelViewSet):
    serializer_class = TransactionSerializer
    queryset = Transaction.objects.all().select_related("account", "category")
    http_method_names = ["get", "post", "head", "options"]

    @action(detail=True, methods=["post"], url_path="reverse")
    def reverse(self, request, pk=None):
        membership = self.get_membership()
        if not membership.can_edit_finances:
            raise PermissionDenied("Viewer access is read-only.")
        entry = self.get_object()
        try:
            reversal = reverse_transaction(workspace=membership.workspace, user=request.user, entry=entry, reason=request.data.get("reason", ""))
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return Response({"reversal_id": reversal.pk, "transaction_id": entry.pk, "status": "reversed"}, status=status.HTTP_201_CREATED)


class TransferViewSet(WorkspaceViewSetMixin, viewsets.ModelViewSet):
    serializer_class = TransferSerializer
    queryset = Transfer.objects.all().select_related("source", "destination")
    http_method_names = ["get", "post", "head", "options"]

    def perform_create(self, serializer):
        membership = self.get_membership()
        if not membership.can_edit_finances:
            raise PermissionDenied("Viewer access is read-only.")
        try:
            serializer.instance = create_transfer(workspace=membership.workspace, user=self.request.user, **serializer.validated_data)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc

    @action(detail=True, methods=["post"], url_path="reverse")
    def reverse(self, request, pk=None):
        membership = self.get_membership()
        if not membership.can_edit_finances:
            raise PermissionDenied("Viewer access is read-only.")
        transfer = self.get_object()
        try:
            reversal = reverse_transfer(workspace=membership.workspace, user=request.user, transfer=transfer, reason=request.data.get("reason", ""))
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return Response({"reversal_id": reversal.pk, "transfer_id": transfer.pk, "status": "reversed"}, status=status.HTTP_201_CREATED)