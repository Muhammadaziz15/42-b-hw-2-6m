from django.urls import path
from apps.testapp.views import (
    AdminPanelAPIView,
    GoogleAuthView,
    LogoutView,
    ProfileStatsView,
    PublicDataView,
    SecretModeratorView,
    UserTokenObtainPairView,
    UserDashboardAPIView,
)
from rest_framework_simplejwt.views import TokenRefreshView


urlpatterns = [
    path('v1/auth/google/', GoogleAuthView.as_view(), name='google-auth'),
    path('token/', UserTokenObtainPairView.as_view(), name='token-obtain-pair'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('profile/stats/', ProfileStatsView.as_view(), name='profile-stats'),
    path('public/', PublicDataView.as_view(), name='public-data'),
    path('secret/', SecretModeratorView.as_view(), name='secret-data'),
    path('admin-panel/', AdminPanelAPIView.as_view(), name='admin-panel'),
    path('user-dashboard/', UserDashboardAPIView.as_view(), name='user-dashboard'),
]