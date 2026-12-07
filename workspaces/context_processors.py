from .models import Membership


def active_workspace(request):
    if not request.user.is_authenticated:
        return {"active_workspace": None, "workspace_memberships": []}
    memberships = list(Membership.objects.filter(user=request.user).select_related("workspace").order_by("workspace__kind", "workspace__name"))
    selected = request.session.get("active_workspace_id")
    active = next((item.workspace for item in memberships if str(item.workspace_id) == str(selected)), None)
    if active is None and memberships:
        active = memberships[0].workspace
        request.session["active_workspace_id"] = active.pk
    return {"active_workspace": active, "workspace_memberships": memberships}