from django.test import TestCase
from django.contrib import admin
from django.urls import reverse
from unittest.mock import Mock, patch
import requests
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
from rest_framework.test import APITestCase
from apps.testapp.admin import CustomUserAdmin
from apps.testapp.models import CustomUser


class CustomUserTests(TestCase):
    def test_regular_user_defaults_to_client_with_optional_profile_fields(self):
        user = CustomUser.objects.create_user(
            email="client@example.com",
            password="secure-test-password",
        )

        self.assertEqual(user.role, CustomUser.Role.CLIENT)
        self.assertEqual(user.bio, "")
        self.assertIsNone(user.birth_date)
        self.assertFalse(user.is_verified)

    def test_superuser_can_be_created_with_email_and_password(self):
        user = CustomUser.objects.create_superuser(
            email="admin@example.com",
            password="secure-test-password",
        )

        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertEqual(user.role, CustomUser.Role.ADMIN)

    def test_custom_user_admin_exposes_profile_and_verification_fields(self):
        user_admin = admin.site._registry[CustomUser]

        self.assertIsInstance(user_admin, CustomUserAdmin)
        self.assertEqual(
            user_admin.list_display,
            ("email", "role", "is_verified", "is_active"),
        )
        self.assertEqual(user_admin.list_filter, ("role", "is_verified"))
        self.assertEqual(user_admin.search_fields, ("email", "username"))
        self.assertIn("bio", user_admin.fieldsets[1][1]["fields"])
        self.assertIn("birth_date", user_admin.fieldsets[1][1]["fields"])
        self.assertIn("is_verified", user_admin.fieldsets[2][1]["fields"])

    def test_admin_can_create_regular_client_user(self):
        admin_user = CustomUser.objects.create_superuser(
            email="admin@example.com",
            password="secure-test-password",
        )
        self.client.force_login(admin_user)

        response = self.client.post(
            reverse("admin:testapp_customuser_add"),
            {
                "email": "new-client@example.com",
                "password1": "secure-test-password",
                "password2": "secure-test-password",
                "role": CustomUser.Role.CLIENT,
                "is_active": "on",
            },
        )

        self.assertEqual(response.status_code, 302)
        user = CustomUser.objects.get(email="new-client@example.com")
        self.assertEqual(user.role, CustomUser.Role.CLIENT)


class RolePermissionEndpointTests(TestCase):
    def setUp(self):
        self.users = {
            role: CustomUser.objects.create_user(
                email=f"{role}@example.com",
                password="secure-test-password",
                role=role,
            )
            for role in (
                CustomUser.Role.ADMIN,
                CustomUser.Role.MODERATOR,
                CustomUser.Role.USER,
                CustomUser.Role.CLIENT,
            )
        }

    def assert_endpoint_access(self, url_name, allowed_role, expected_message):
        for role, user in self.users.items():
            with self.subTest(role=role):
                self.client.force_login(user)
                response = self.client.get(reverse(url_name))

                if role == allowed_role:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json(), {"message": expected_message})
                else:
                    self.assertEqual(response.status_code, 403)

        self.client.logout()
        response = self.client.get(reverse(url_name))
        self.assertEqual(response.status_code, 403)

    def test_admin_panel_is_available_only_to_admin(self):
        self.assert_endpoint_access(
            "admin-panel",
            CustomUser.Role.ADMIN,
            "Добро пожаловать в панель администратора!",
        )

    def test_user_dashboard_is_available_only_to_regular_user(self):
        self.assert_endpoint_access(
            "user-dashboard",
            CustomUser.Role.USER,
            "Личный кабинет пользователя",
        )


class SimpleJWTEndpointTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            email="jwt-user@example.com",
            password="secure-test-password",
            username="jwt-user",
            role=CustomUser.Role.USER,
        )

    def test_token_obtain_returns_user_details(self):
        response = self.client.post(
            reverse("token-obtain-pair"),
            {
                "email": self.user.email,
                "password": "secure-test-password",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {
                key: response.data[key]
                for key in ("id", "email", "username", "role")
            },
            {
                "id": self.user.id,
                "email": self.user.email,
                "username": self.user.username,
                "role": self.user.role,
            },
        )
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        access = AccessToken(response.data["access"])
        refresh = RefreshToken(response.data["refresh"])
        self.assertEqual(access["exp"] - access["iat"], 15 * 60)
        self.assertEqual(refresh["exp"] - refresh["iat"], 7 * 24 * 60 * 60)

    def test_logout_blacklists_refresh_token(self):
        token_response = self.client.post(
            reverse("token-obtain-pair"),
            {
                "email": self.user.email,
                "password": "secure-test-password",
            },
        )
        refresh = token_response.data["refresh"]
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_response.data['access']}"
        )

        logout_response = self.client.post(
            reverse("logout"),
            {"refresh": refresh},
        )
        refresh_response = self.client.post(
            reverse("token-refresh"),
            {"refresh": refresh},
        )

        self.assertEqual(
            logout_response.status_code,
            200,
            logout_response.data,
        )
        self.assertEqual(refresh_response.status_code, 401)

    def test_profile_stats_requires_authentication_and_returns_user_stats(self):
        response = self.client.get(reverse("profile-stats"))
        self.assertEqual(response.status_code, 403)

        token_response = self.client.post(
            reverse("token-obtain-pair"),
            {
                "email": self.user.email,
                "password": "secure-test-password",
            },
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_response.data['access']}"
        )
        response = self.client.get(reverse("profile-stats"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["email"], self.user.email)
        self.assertEqual(response.data["role"], self.user.role)
        self.assertFalse(response.data["is_staff"])
        self.assertEqual(
            response.data["date_joined"],
            self.user.date_joined,
        )


class GoogleAuthEndpointTests(APITestCase):
    @patch("apps.testapp.services.requests.get")
    @patch("apps.testapp.services.requests.post")
    def test_google_auth_creates_user_and_returns_custom_jwt_claims(
        self, mock_post, mock_get
    ):
        token_response = Mock()
        token_response.json.return_value = {"access_token": "google-access-token"}
        profile_response = Mock()
        profile_response.json.return_value = {
            "email": "google-user@example.com",
            "name": "Google User",
            "given_name": "Google",
            "family_name": "User",
        }
        mock_post.return_value = token_response
        mock_get.return_value = profile_response

        response = self.client.post(
            reverse("google-auth"),
            {"code": "authorization-code"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["is_new_user"])
        user = CustomUser.objects.get(email="google-user@example.com")
        self.assertEqual(user.username, "google-user")
        self.assertFalse(user.has_usable_password())
        access = AccessToken(response.data["access"])
        refresh = RefreshToken(response.data["refresh"])
        for token in (access, refresh):
            self.assertEqual(token["email"], user.email)
            self.assertEqual(token["role"], user.role)

    @patch("apps.testapp.services.requests.post")
    def test_google_auth_rejects_google_token_exchange_error(self, mock_post):
        mock_post.side_effect = requests.RequestException("Google unavailable")

        response = self.client.post(
            reverse("google-auth"),
            {"code": "invalid-code"},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(CustomUser.objects.count(), 0)
