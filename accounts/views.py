from urllib.parse import urlsplit

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from .forms import LoginForm, ProfileForm, SignupForm
from .models import User
from .security_views import send_email_confirmation


def next_page(request, fallback):
    target = request.POST.get("next", request.GET.get("next", ""))
    if not target.startswith("/") or not url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return fallback
    auth_paths = {reverse(f"accounts:{name}") for name in ("login", "signup", "logout")}
    return fallback if urlsplit(target).path in auth_paths else target


@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def signup(request):
    if request.user.is_authenticated:
        return redirect(next_page(request, account_home(request.user)))
    target = next_page(request, "")
    form = SignupForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            user = form.save()
        except IntegrityError:
            form.add_error("email", "An account already uses this email address.")
        else:
            login(request, user)
            messages.success(request, "Your account is ready.")
            return redirect(target or account_home(user))
    return render(request, "accounts/form.html", {"form": form, "title": "Create an account", "next": target})


def account_home(user):
    return reverse("dashboard:overview" if user.is_staff else "catalog:storefront")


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
    messages.success(request, "You’re signed out.")
    return redirect("catalog:storefront")


@login_required
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def profile(request):
    account = request.user
    if request.method == "POST":
        account = User.objects.get(pk=request.user.pk)
        form = ProfileForm(account, request.POST)
    else:
        form = ProfileForm(account)

    if form.is_valid():
        account.first_name = form.cleaned_data["first_name"]
        account.save(update_fields=["first_name"])

        new_email = form.cleaned_data["email"]
        if new_email == account.email:
            messages.success(request, "Profile updated.")
        else:
            # The sign-in address changes only when the new address is confirmed.
            send_email_confirmation(request, account, new_email)
            messages.success(request, "Check your new email address for a confirmation link.")
        return redirect("accounts:profile")

    return render(request, "accounts/form.html", {"form": form, "title": "Account settings"})
