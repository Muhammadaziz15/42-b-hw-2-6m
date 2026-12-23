from django.contrib.auth import get_user_model
from apps.testapp.permissions import IsAdminOnly, IsModeratorOrAdmin, IsUserOnly
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenBlacklistView, TokenObtainPairView

from apps.testapp.serializers import GoogleAuthSerializer, UserTokenObtainPairSerializer
from apps.testapp.services import get_google_access_token, get_google_user_info


class UserTokenObtainPairView(TokenObtainPairView):
    serializer_class = UserTokenObtainPairSerializer


class GoogleAuthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = [JWTAuthentication]

    def post(self, request):
        serializer = GoogleAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        access_token = get_google_access_token(serializer.validated_data["code"])
        google_user = get_google_user_info(access_token)
        email = google_user["email"]

        user_model = get_user_model()
        user = user_model.objects.filter(email__iexact=email).first()
        is_new_user = user is None

        if is_new_user:
            username = email.split("@", 1)[0]
            user = user_model(
                email=email,
                username=username,
                first_name=google_user.get("given_name", ""),
                last_name=google_user.get("family_name", ""),
            )
            user.set_unusable_password()
            user.save()

        refresh = RefreshToken.for_user(user)
        refresh["email"] = user.email
        refresh["role"] = user.role
        access = refresh.access_token

        return Response(
            {
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "username": user.username,
                    "name": google_user.get("name", ""),
                    "role": user.role,
                },
                "is_new_user": is_new_user,
                "access": str(access),
                "refresh": str(refresh),
            }
        )


class LogoutView(TokenBlacklistView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]


class ProfileStatsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response(
            {
                'email': user.email,
                'role': user.role,
                'is_staff': user.is_staff,
                'date_joined': user.date_joined,
            }
        )


class PublicDataView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"message": f"Привет, {request.user.email}! Это обычные данные."})


# Эндпоинт 2: Доступен ТОЛЬКО Модераторам и Админам
class SecretModeratorView(APIView):
    permission_classes = [IsModeratorOrAdmin]

    def get(self, request):
        return Response({"message": f"Секретная панель! Твоя роль: {request.user.role}."})


class AdminPanelAPIView(APIView):
    permission_classes = [IsAdminOnly]

    def get(self, request):
        return Response({"message": "Добро пожаловать в панель администратора!"})


class UserDashboardAPIView(APIView):
    permission_classes = [IsUserOnly]

    def get(self, request):
        return Response({"message": "Личный кабинет пользователя"})