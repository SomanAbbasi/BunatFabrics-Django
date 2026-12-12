from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AccountTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="first@example.com", first_name="Buyer", password="example-password-1",
        )

    def emailed_link(self):
        return next(word for word in mail.outbox[-1].body.split() if word.startswith("http"))

    def test_email_change_requires_confirmation_and_link_is_single_use(self):
        self.client.force_login(self.user)
        settings = reverse("accounts:profile")
        self.assertRedirects(self.client.post(settings, {
            "first_name": "Buyer", "email": "new@example.com", "current_password": "example-password-1",
        }), settings)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "first@example.com")
        confirmation = urlsplit(self.emailed_link()).path
        self.assertContains(self.client.get(confirmation), "Confirm email address")
        self.assertRedirects(self.client.post(confirmation), settings)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new@example.com")
        self.assertEqual(self.client.post(confirmation).status_code, 404)

    def test_password_reset_invalidates_token(self):
        self.assertRedirects(self.client.post(reverse("accounts:forgot_password"), {
            "email": self.user.email,
        }), reverse("accounts:login"))
        token_path = urlsplit(self.emailed_link()).path
        confirmation = self.client.get(token_path).url
        self.assertContains(self.client.get(confirmation), "Set a new password")
        self.assertRedirects(self.client.post(confirmation, {
            "new_password1": "replacement-password-2", "new_password2": "replacement-password-2",
        }), reverse("accounts:login"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("replacement-password-2"))
        self.assertEqual(self.client.get(token_path).status_code, 404)
