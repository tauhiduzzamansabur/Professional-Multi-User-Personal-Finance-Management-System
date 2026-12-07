from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Invitation, Membership, Workspace


@login_required
def switch_workspace(request, workspace_id):
    if request.method != "POST":
        return redirect("dashboard")
    membership = get_object_or_404(Membership, workspace_id=workspace_id, user=request.user)
    request.session["active_workspace_id"] = membership.workspace_id
    return redirect(request.POST.get("next") or "dashboard")


@login_required
def family(request):
    if request.method == "POST" and request.POST.get("action") == "create":
        name = request.POST.get("name", "").strip()
        if not name:
            messages.error(request, "Add a name for your family space.")
        else:
            workspace = Workspace.objects.create(name=name[:120], kind=Workspace.Kind.FAMILY, currency=request.user.preferred_currency, created_by=request.user)
            Membership.objects.create(workspace=workspace, user=request.user, role=Membership.Role.OWNER)
            from finance.services import ensure_workspace_finance_setup
            ensure_workspace_finance_setup(workspace)
            request.session["active_workspace_id"] = workspace.pk
            request.session["active_family_workspace_id"] = workspace.pk
            messages.success(request, "Family space created.")
        return redirect("family")

    family_memberships = list(Membership.objects.filter(user=request.user, workspace__kind=Workspace.Kind.FAMILY).select_related("workspace").order_by("workspace__name"))
    selected_id = request.session.get("active_family_workspace_id")
    membership = next((item for item in family_memberships if str(item.workspace_id) == str(selected_id)), None)
    membership = membership or (family_memberships[0] if family_memberships else None)
    if membership:
        request.session["active_family_workspace_id"] = membership.workspace_id
    if request.method == "POST" and request.POST.get("action") == "select_family":
        requested_id = request.POST.get("workspace_id")
        if any(str(item.workspace_id) == str(requested_id) for item in family_memberships):
            request.session["active_family_workspace_id"] = int(requested_id)
            request.session["active_workspace_id"] = int(requested_id)
        return redirect("family")
    if request.method == "POST" and request.POST.get("action") == "invite" and membership:
        if not membership.can_manage:
            messages.error(request, "Only an owner or admin can invite members.")
        else:
            email = request.POST.get("email", "").strip().lower()
            role = request.POST.get("role", Membership.Role.MEMBER)
            if role == Membership.Role.OWNER:
                messages.error(request, "Ownership can only be assigned by transferring the family space.")
            elif role == Membership.Role.ADMIN and membership.role != Membership.Role.OWNER:
                messages.error(request, "Only the owner can assign an admin role.")
            elif role not in {Membership.Role.ADMIN, Membership.Role.MEMBER, Membership.Role.VIEWER}:
                messages.error(request, "Choose a valid family role.")
            elif email and email == request.user.email.lower():
                messages.error(request, "You already have access to this family space.")
            elif email:
                existing = Invitation.objects.filter(workspace=membership.workspace, email=email, accepted_at__isnull=True, revoked_at__isnull=True).first()
                if existing and existing.expires_at > timezone.now():
                    existing.role = role
                    existing.invited_by = request.user
                    existing.expires_at = timezone.now() + timedelta(days=7)
                    existing.save(update_fields=["role", "invited_by", "expires_at"])
                else:
                    if existing:
                        existing.revoked_at = timezone.now()
                        existing.save(update_fields=["revoked_at"])
                    existing = Invitation.objects.create(workspace=membership.workspace, email=email, role=role, invited_by=request.user)
                invite_url = request.build_absolute_uri(f"/family/invite/{existing.token}/")
                send_mail(
                    subject=f"Invitation to {membership.workspace.name} on HisabTrack",
                    message=f"You have been invited to join {membership.workspace.name} as a {role}. Sign in using {email} and accept your invitation here: {invite_url}",
                    from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "HisabTrack <no-reply@localhost>"),
                    recipient_list=[email],
                    fail_silently=False,
                )
                messages.success(request, "Invitation created. Share the invite link with your family member.")
        return redirect("family")
    if request.method == "POST" and membership:
        target_id = request.POST.get("membership_id")
        target = Membership.objects.filter(workspace=membership.workspace, pk=target_id).select_related("user").first()
        action = request.POST.get("action")
        if target and action == "role" and membership.role == Membership.Role.OWNER and target.role != Membership.Role.OWNER:
            role = request.POST.get("role")
            if role in {Membership.Role.ADMIN, Membership.Role.MEMBER, Membership.Role.VIEWER}:
                target.role = role
                target.save(update_fields=["role"])
                messages.success(request, f"{target.user} is now a {target.get_role_display().lower()}.")
            else:
                messages.error(request, "Choose a valid role.")
        elif target and action == "remove_member" and target.pk != membership.pk:
            can_remove = membership.role == Membership.Role.OWNER or (membership.role == Membership.Role.ADMIN and target.role in {Membership.Role.MEMBER, Membership.Role.VIEWER})
            if can_remove:
                target.delete()
                messages.success(request, "Family member access has been removed.")
            else:
                messages.error(request, "You do not have permission to remove this member.")
        elif action == "transfer_ownership" and membership.role == Membership.Role.OWNER and target and target.pk != membership.pk:
            with transaction.atomic():
                locked = Membership.objects.select_for_update().filter(workspace=membership.workspace).order_by("pk")
                locked_target = locked.get(pk=target.pk)
                locked_owner = locked.get(pk=membership.pk)
                if locked_owner.role != Membership.Role.OWNER or locked_target.role == Membership.Role.OWNER:
                    messages.error(request, "Ownership changed while this request was being processed. Refresh and try again.")
                    return redirect("family")
                locked_owner.role = Membership.Role.ADMIN
                locked_owner.save(update_fields=["role"])
                locked_target.role = Membership.Role.OWNER
                locked_target.save(update_fields=["role"])
            messages.success(request, f"Ownership transferred to {target.user}.")
        elif action in {"role", "remove_member", "transfer_ownership"}:
            messages.error(request, "You do not have permission to perform that family action.")
        elif action == "revoke_invitation" and membership.can_manage:
            invite = Invitation.objects.filter(workspace=membership.workspace, pk=request.POST.get("invitation_id"), accepted_at__isnull=True, revoked_at__isnull=True).first()
            if invite:
                invite.revoked_at = timezone.now()
                invite.save(update_fields=["revoked_at"])
                messages.success(request, "Invitation revoked.")
        return redirect("family")
    invitations = Invitation.objects.filter(workspace=membership.workspace, accepted_at__isnull=True, revoked_at__isnull=True) if membership else []
    return render(request, "workspaces/family.html", {"family_membership": membership, "family_memberships": family_memberships, "family_members": membership.workspace.memberships.select_related("user").order_by("role", "user__first_name", "user__username") if membership else [], "invitations": invitations, "now": timezone.now()})


@login_required
def accept_invitation(request, token):
    invitation = get_object_or_404(Invitation, token=token, accepted_at__isnull=True, revoked_at__isnull=True, email__iexact=request.user.email)
    if invitation.expires_at <= timezone.now():
        return render(request, "workspaces/accept_invitation.html", {"invitation": invitation, "expired": True}, status=410)
    if request.method == "POST":
        return _accept_invitation(request, token)
    return render(request, "workspaces/accept_invitation.html", {"invitation": invitation})


@login_required
@require_POST
@transaction.atomic
def _accept_invitation(request, token):
    invitation = get_object_or_404(Invitation.objects.select_for_update(), token=token, accepted_at__isnull=True, revoked_at__isnull=True, email__iexact=request.user.email, expires_at__gt=timezone.now())
    Membership.objects.get_or_create(workspace=invitation.workspace, user=request.user, defaults={"role": invitation.role})
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_at"])
    messages.success(request, f"You joined {invitation.workspace.name}.")
    return redirect("dashboard")