from django.conf import settings
from django.contrib import messages
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.views import PasswordChangeView, PasswordResetView
from django.core import signing
from django.core.mail import send_mail
from django.db import IntegrityError
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views import View

from .models import User

EMAIL_CHANGE_SALT = "accounts.email-change"


def email_change_proof(user):
    # Changing the email or password invalidates outstanding links.
    return salted_hmac(EMAIL_CHANGE_SALT, f"{user.email}:{user.password}").hexdigest()


def send_email_confirmation(request, user, new_email):
    token = signing.dumps(
        {"id": user.pk, "email": new_email, "proof": email_change_proof(user)},
        salt=EMAIL_CHANGE_SALT,
    )
    link = request.build_absolute_uri(reverse("accounts:verify_email", args=[token]))
    send_mail(
        "Confirm your Bunat Fabrics email",
        f"Open this link to confirm your new email address: {link}",
        settings.DEFAULT_FROM_EMAIL,
        [new_email],
    )


def expired_link(request, action_url, action_label):
    return render(request, "errors/page.html", {
        "code": 404,
        "title": "This link is no longer valid",
        "description": "Request a new link to continue.",
        "action_url": action_url,
        "action_label": action_label,
    }, status=404)


class VerifyEmailView(LoginRequiredMixin, View):
    http_method_names = ["get", "post"]

    def dispatch(self, request, *args, **kwargs):
        response = super().dispatch(request, *args, **kwargs)
        if request.user.is_authenticated:
            add_never_cache_headers(response)
        return response

    def get_email_change(self, token):
        try:
            change = signing.loads(token, salt=EMAIL_CHANGE_SALT, max_age=3600)
        except signing.BadSignature:
            return None
        user = self.request.user
        if change["id"] == user.pk and constant_time_compare(change["proof"], email_change_proof(user)):
            return change

    def invalid_link(self):
        return expired_link(self.request, "accounts:profile", "Account settings")

    def get(self, request, token):
        change = self.get_email_change(token)
        if change is None:
            return self.invalid_link()
        return render(request, "accounts/confirm.html", {
            "title": "Confirm email address", "email": change["email"],
        })

    def post(self, request, token):
        change = self.get_email_change(token)
        if change is None:
            return self.invalid_link()

        user = request.user
        try:
            updated = User.objects.filter(pk=user.pk, email=user.email, password=user.password).update(
                email=change["email"]
            )
        except IntegrityError:
            messages.error(request, "That email address is already in use.")
        else:
            if not updated:
                return self.invalid_link()
            messages.success(request, "Email address updated.")
        return redirect("accounts:profile")


class ChangePasswordView(PasswordChangeView):
    http_method_names = ["get", "post"]
    template_name = "accounts/form.html"
    extra_context = {"title": "Change password"}
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Password updated.")
        return response


class ForgotPasswordView(PasswordResetView):
    http_method_names = ["get", "post"]
    template_name = "accounts/form.html"
    extra_context = {"title": "Reset password"}
    email_template_name = "accounts/reset_email.txt"
    success_url = reverse_lazy("accounts:login")

    def dispatch(self, request, *args, **kwargs):
        response = super().dispatch(request, *args, **kwargs)
        add_never_cache_headers(response)
        return response

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "If there is an account with that email, a reset link has been sent.")
        return response


class ResetPasswordView(View):
    http_method_names = ["get", "post"]
    session_key = "password_reset_token"

    def dispatch(self, request, *args, **kwargs):
        request.sensitive_post_parameters = "__ALL__"
        response = super().dispatch(request, *args, **kwargs)
        add_never_cache_headers(response)
        return response

    def get(self, request, uid, token):
        response = self.check_reset_token(uid, token)
        if response is not None:
            return response
        return self.show_form(request, SetPasswordForm(self.user))

    def post(self, request, uid, token):
        response = self.check_reset_token(uid, token)
        if response is not None:
            return response

        form = SetPasswordForm(self.user, request.POST)
        if not form.is_valid():
            return self.show_form(request, form)
        form.save()
        request.session.pop(self.session_key, None)
        messages.success(request, "Password reset. Sign in with your new password.")
        return redirect("accounts:login")

    def show_form(self, request, form):
        return render(request, "accounts/form.html", {"form": form, "title": "Set a new password"})

    def check_reset_token(self, uid, token):
        try:
            user_id = force_str(urlsafe_base64_decode(uid))
            self.user = User.objects.get(pk=user_id, is_active=True)
        except (User.DoesNotExist, ValueError, OverflowError):
            return self.invalid_link()

        session = self.request.session
        if token == "confirm":
            if not default_token_generator.check_token(self.user, session.get(self.session_key)):
                return self.invalid_link()
            return None

        if not default_token_generator.check_token(self.user, token):
            return self.invalid_link()
        # Keep the reset token in the session while the password form is open.
        session[self.session_key] = token
        return redirect("accounts:reset_password", uid=uid, token="confirm")

    def invalid_link(self):
        return expired_link(self.request, "accounts:forgot_password", "Request a reset link")
