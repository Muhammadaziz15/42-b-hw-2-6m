from django.test import TestCase
from django.contrib import admin
from django.urls import reverse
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
