from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from config.auth_api import TokenBlacklistThrottledView, TokenObtainThrottledView, TokenRefreshThrottledView
from reports.views import health, summary, transaction_pdf

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="dashboard", permanent=False)),
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    path("reports/transactions.pdf", transaction_pdf, name="transaction_pdf"),
    path("", include("finance.urls")),
    path("", include("accounts.urls")),
    path("", include("budgets.urls")),
    path("", include("workspaces.urls")),
    path("api/auth/token/", TokenObtainThrottledView.as_view(), name="token_obtain_pair"),
    path("api/auth/token/refresh/", TokenRefreshThrottledView.as_view(), name="token_refresh"),
    path("api/auth/token/blacklist/", TokenBlacklistThrottledView.as_view(), name="token_blacklist"),
    path("api/reports/summary/", summary, name="api-report-summary"),
    path("api/", include("finance.api_urls")),
]