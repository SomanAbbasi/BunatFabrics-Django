from urllib.parse import urlsplit
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AccountTests(TestCase):
    password = "example-password-1"

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email=f"{uuid4()}@example.test", first_name="Buyer", password=self.password,
        )

    def emailed_link(self):
        return next(word for word in mail.outbox[-1].body.split() if word.startswith("http"))

    def test_email_change_requires_confirmation_and_link_is_single_use(self):
        self.client.force_login(self.user)
        settings = reverse("accounts:profile")
        original_email = self.user.email
        new_email = f"{uuid4()}@example.test"
        self.assertRedirects(self.client.post(settings, {
            "first_name": "Buyer", "email": new_email, "current_password": self.password,
        }), settings)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, original_email)
        confirmation = urlsplit(self.emailed_link()).path
        self.assertContains(self.client.get(confirmation), "Confirm email address")
        self.assertRedirects(self.client.post(confirmation), settings)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, new_email)
        self.assertEqual(self.client.post(confirmation).status_code, 404)

    def test_profile_accepts_spaces_at_the_edges_of_a_password(self):
        password = "  example-password-1  "
        self.user.set_password(password)
        self.user.save()
        self.client.force_login(self.user)
        self.client.post(reverse("accounts:profile"), {
            "first_name": "New Name", "email": self.user.email, "current_password": password,
        })
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "New Name")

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

    def test_sign_up_returns_to_checkout_and_logout_returns_to_store(self):
        checkout = reverse("orders:checkout")
        session = self.client.session
        session["cart"] = {"12": 2}
        session.save()
        response = self.client.post(reverse("accounts:signup"), {
            "first_name": "Fabric Buyer", "email": f"{uuid4()}@example.test",
            "password1": "signup-password-456", "password2": "signup-password-456", "next": checkout,
        })
        self.assertRedirects(response, checkout, fetch_redirect_response=False)
        self.assertIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.session["cart"], {"12": 2})
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        signed_out = self.client.post(reverse("accounts:logout"), follow=True)
        self.assertRedirects(signed_out, reverse("catalog:storefront"))
        self.assertContains(signed_out, "You’re signed out.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_has_friendly_feedback_and_role_based_redirects(self):
        endpoint = reverse("accounts:login")
        self.assertContains(self.client.post(endpoint, {
            "username": self.user.email, "password": "incorrect",
        }), "The email or password is incorrect.")
        self.assertRedirects(self.client.post(endpoint, {
            "username": self.user.email, "password": self.password, "next": "//example.net/",
        }), reverse("catalog:storefront"))
        self.client.logout()
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        self.assertRedirects(self.client.post(endpoint, {
            "username": self.user.email, "password": self.password,
        }), reverse("dashboard:overview"))

    def test_expected_error_pages_keep_http_status(self):
        with self.settings(DEBUG=True):
            for path in ("/missing-page/", reverse("catalog:product_detail", args=[999])):
                self.assertContains(self.client.get(path), "Page not found", status_code=404)
        self.client.force_login(self.user)
        self.assertContains(
            self.client.get(reverse("dashboard:overview")), "Access restricted", status_code=403,
        )
        browser = Client(enforce_csrf_checks=True)
        self.assertContains(
            browser.post(reverse("accounts:logout")), "Your form expired", status_code=403,
        )
