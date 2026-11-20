"""
Tests for security requirements:
- Argon2 password hashing
- Password validator minimum 10 characters
- django-axes lockout settings
- Session expiry of 4 hours
"""
from django.test import TestCase
from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


class SecurityConfigurationTestCase(TestCase):
    def test_argon2_is_primary_hasher(self):
        primary_hasher = settings.PASSWORD_HASHERS[0]
        self.assertIn('Argon2PasswordHasher', primary_hasher)

    def test_user_password_hashes_with_argon2(self):
        user = User.objects.create_user(username='argon_user', password='MySecurePassword2026!')
        self.assertTrue(user.password.startswith('argon2'), f"Password should be hashed with argon2: {user.password}")

    def test_password_minimum_length_validator_10_chars(self):
        # 9 chars -> invalid
        with self.assertRaises(ValidationError):
            validate_password('Short9!')

        # 10 chars -> valid
        try:
            validate_password('LongPass10!')
        except ValidationError:
            self.fail("10 character password should pass validation.")

    def test_session_cookie_age_4_hours(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 14400, "Session cookie age must be 4 hours (14,400 seconds).")
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, 'Lax')

    def test_axes_lockout_configured(self):
        self.assertEqual(settings.AXES_FAILURE_LIMIT, 5, "Axes failure limit must be 5.")
        self.assertEqual(settings.AXES_COOLOFF_TIME.total_seconds(), 1800, "Axes cooloff must be 30 minutes (1800s).")
