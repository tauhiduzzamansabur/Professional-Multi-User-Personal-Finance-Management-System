from django.urls import path

from . import views

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("transactions/", views.transactions, name="transactions"),
    path("transactions/export/", views.export_transactions, name="export_transactions"),
    path("transactions/<int:transaction_id>/delete/", views.transaction_delete, name="transaction_delete"),
    path("transactions/<int:transaction_id>/reverse/", views.transaction_reverse, name="transaction_reverse"),
    path("accounts/", views.accounts, name="accounts"),
    path("accounts/transfer/", views.transfer, name="transfer"),
    path("accounts/transfers/<int:transfer_id>/reverse/", views.transfer_reverse, name="transfer_reverse"),
    path("categories/", views.categories, name="categories"),
]