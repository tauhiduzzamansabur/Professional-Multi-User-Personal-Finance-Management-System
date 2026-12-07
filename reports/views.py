from django.db import connection
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response


def health(request):
    connection.ensure_connection()
    return JsonResponse({"status": "ok"})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def summary(request):
    from datetime import date
    from django.db.models import Sum
    from finance.models import Transaction
    from workspaces.models import Membership

    membership = Membership.objects.filter(user=request.user, workspace_id=request.GET.get("workspace")).first() if request.GET.get("workspace") else Membership.objects.filter(user=request.user).order_by("workspace__kind").first()
    if membership is None:
        return Response({"detail": "Workspace access required."}, status=403)
    try:
        year = int(request.GET.get("year", date.today().year))
        if year < 2000 or year > 2200:
            raise ValueError
    except ValueError:
        return Response({"year": ["Enter a year between 2000 and 2200."]}, status=400)
    rows = Transaction.objects.filter(workspace=membership.workspace, occurred_on__year=year, reversal__isnull=True).values("kind", "occurred_on__month").annotate(total=Sum("amount")).order_by("occurred_on__month")
    return Response({"workspace": membership.workspace.name, "year": year, "monthly_totals": list(rows)})


@login_required
def transaction_pdf(request):
    from decimal import Decimal
    from django.db.models import Sum
    from finance.models import Transaction
    from finance.views import _filtered_transactions, _workspace

    membership = _workspace(request)
    if membership is None:
        return JsonResponse({"detail": "Workspace access required."}, status=403)
    queryset = _filtered_transactions(request, membership.workspace)
    totals = queryset.filter(reversal__isnull=True).values("kind").annotate(total=Sum("amount"))
    total_map = {row["kind"]: row["total"] or Decimal("0.00") for row in totals}
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="hisabtrack-report.pdf"'
    document = SimpleDocTemplate(response, pagesize=letter, rightMargin=0.55 * inch, leftMargin=0.55 * inch, topMargin=0.55 * inch, bottomMargin=0.55 * inch)
    styles = getSampleStyleSheet()
    story = [Paragraph("HisabTrack · Transaction report", styles["Title"]), Paragraph(membership.workspace.name, styles["Heading2"]), Spacer(1, 10)]
    story.append(Paragraph(f"Income: {membership.workspace.currency} {total_map.get('income', Decimal('0.00')):.2f} &nbsp;&nbsp; Expenses: {membership.workspace.currency} {total_map.get('expense', Decimal('0.00')):.2f} &nbsp;&nbsp; Entries: {queryset.count()}", styles["Normal"]))
    story.append(Spacer(1, 14))
    rows = [["Date", "Type", "Description", "Category", "Account", "Amount", "Status"]]
    for entry in queryset.select_related("category", "account").iterator():
        rows.append([entry.occurred_on.strftime("%Y-%m-%d"), entry.get_kind_display(), entry.description[:44], entry.category.name[:24], entry.account.name[:20], f"{membership.workspace.currency} {entry.amount:.2f}", "Reversed" if entry.is_reversed else "Posted"])
    table = Table(rows, repeatRows=1, colWidths=[0.68 * inch, 0.58 * inch, 1.75 * inch, 0.92 * inch, 0.88 * inch, 1.0 * inch, 0.72 * inch])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f6956")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#dce5df")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7f4")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(table)
    document.build(story)
    return response