from rest_framework.routers import DefaultRouter

from .api import AccountViewSet, TransactionViewSet, TransferViewSet

router = DefaultRouter()
router.register("accounts", AccountViewSet, basename="api-account")
router.register("transactions", TransactionViewSet, basename="api-transaction")
router.register("transfers", TransferViewSet, basename="api-transfer")
urlpatterns = router.urls