from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.mail import send_mail
from django.db import IntegrityError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.encoding import force_str
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_decode
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from .forms import LoginForm, ProfileForm, SignupForm
from .models import User

EMAIL_CHANGE_SALT = "accounts.email-change"


def next_page(request, fallback):
    target = request.POST.get("next", request.GET.get("next", ""))
    if url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return target
    return fallback


@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def signup(request):
    if request.user.is_authenticated:
        return redirect("accounts:profile")
    target = next_page(request, "")
    form = SignupForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            form.save()
        except IntegrityError:
            form.add_error("email", "An account already uses this email address.")
        else:
            messages.success(request, "Account created. Sign in to continue.")
            login_url = reverse("accounts:login")
            if target:
                login_url += "?" + urlencode({"next": target})
            return redirect(login_url)
    return render(request, "accounts/form.html", {"form": form, "title": "Create an account", "next": target})


def account_home(user):
    return reverse("dashboard:overview" if user.is_staff else "orders:list")


@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def sign_in(request):
    if request.user.is_authenticated:
        return redirect(next_page(request, account_home(request.user)))
    form = LoginForm(request, request.POST if request.method == "POST" else None)
    if form.is_valid():
        user = form.get_user()
        login(request, user)
        return redirect(next_page(request, account_home(user)))
    return render(request, "accounts/form.html", {
        "form": form, "title": "Sign in", "next": next_page(request, ""),
    })


@require_POST
def sign_out(request):
    logout(request)
    return redirect("accounts:login")


def email_change_proof(user):
    return salted_hmac(EMAIL_CHANGE_SALT, f"{user.email}:{user.password}").hexdigest()


@login_required
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def profile(request):
    form = ProfileForm(request.POST if request.method == "POST" else None, instance=request.user)
    if form.is_valid():
        user = form.save(commit=False)
        new_email = user.email
        user.email = form.saved_email
        user.save(update_fields=["first_name"])
        if new_email != user.email:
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
            messages.success(request, "Check your new email address for a confirmation link.")
        else:
            messages.success(request, "Profile updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/form.html", {"form": form, "title": "Account settings"})


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def verify_email(request, token):
    try:
        change = signing.loads(token, salt=EMAIL_CHANGE_SALT, max_age=3600)
    except signing.BadSignature as error:
        raise Http404("This confirmation link has expired or is invalid.") from error

    user = request.user
    if change["id"] != user.pk or not constant_time_compare(change["proof"], email_change_proof(user)):
        raise Http404("This confirmation link has expired or is invalid.")

    if request.method == "POST":
        original_email = user.email
        try:
            updated = User.objects.filter(pk=user.pk, email=original_email, password=user.password).update(
                email=change["email"]
            )
        except IntegrityError:
            messages.error(request, "That email address is already in use.")
        else:
            if not updated:
                raise Http404("This confirmation link has expired or is invalid.")
            messages.success(request, "Email address updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/confirm.html", {
        "title": "Confirm email address", "email": change["email"],
    })


@login_required
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST if request.method == "POST" else None)
    if form.is_valid():
        update_session_auth_hash(request, form.save())
        messages.success(request, "Password updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/form.html", {"form": form, "title": "Change password"})


@never_cache
@require_http_methods(["GET", "POST"])
def forgot_password(request):
    form = PasswordResetForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        form.save(request=request, use_https=request.is_secure(), email_template_name="accounts/reset_email.txt")
        messages.success(request, "If there is an account with that email, a reset link has been sent.")
        return redirect("accounts:login")
    return render(request, "accounts/form.html", {"form": form, "title": "Reset password"})


@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def reset_password(request, uid, token):
    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(pk=user_id, is_active=True)
    except (User.DoesNotExist, ValueError, OverflowError) as error:
        raise Http404("This reset link has expired or is invalid.") from error

    session_key = "password_reset_token"
    if token != "confirm":
        if not default_token_generator.check_token(user, token):
            raise Http404("This reset link has expired or is invalid.")
        request.session[session_key] = token
        return redirect("accounts:reset_password", uid=uid, token="confirm")

    if not default_token_generator.check_token(user, request.session.get(session_key)):
        raise Http404("This reset link has expired or is invalid.")

    form = SetPasswordForm(user, request.POST if request.method == "POST" else None)
    if form.is_valid():
        form.save()
        request.session.pop(session_key, None)
        messages.success(request, "Password reset. Sign in with your new password.")
        return redirect("accounts:login")
    return render(request, "accounts/form.html", {"form": form, "title": "Set a new password"})
