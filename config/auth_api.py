from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.views import TokenBlacklistView, TokenObtainPairView, TokenRefreshView


class TokenObtainThrottledView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "jwt_token"


class TokenRefreshThrottledView(TokenRefreshView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "jwt_refresh"


class TokenBlacklistThrottledView(TokenBlacklistView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "jwt_refresh"