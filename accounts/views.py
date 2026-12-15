from urllib.parse import urlsplit

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.db import IntegrityError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.cache import add_never_cache_headers
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from .forms import LoginForm, ProfileForm, SignupForm
from .models import User
from .security_views import send_email_confirmation


def next_page(request):
    target = request.POST.get("next", request.GET.get("next", ""))
    if not target.startswith("/") or not url_has_allowed_host_and_scheme(
        target, {request.get_host()}, request.is_secure()
    ):
        return ""
    auth_paths = {reverse(name) for name in ("accounts:login", "accounts:signup", "accounts:logout")}
    return "" if urlsplit(target).path in auth_paths else target


def account_home(user):
    return reverse("dashboard:overview" if user.is_staff else "catalog:storefront")


class SignupView(View):
    http_method_names = ["get", "post"]

    def dispatch(self, request, *args, **kwargs):
        request.sensitive_post_parameters = "__ALL__"
        response = super().dispatch(request, *args, **kwargs)
        add_never_cache_headers(response)
        return response

    def get(self, request):
        target = next_page(request)
        if request.user.is_authenticated:
            return redirect(target or account_home(request.user))
        return self.show_form(request, SignupForm(), target)

    def post(self, request):
        target = next_page(request)
        if request.user.is_authenticated:
            return redirect(target or account_home(request.user))
        return self.register(request, target)

    def register(self, request, target):
        form = SignupForm(request.POST)
        if form.is_valid():
            try:
                user = form.save()
            except IntegrityError:
                form.add_error("email", "An account already uses this email address.")
            else:
                login(request, user)
                messages.success(request, "Your account is ready.")
                return redirect(target or account_home(user))
        return self.show_form(request, form, target)

    def show_form(self, request, form, target):
        return render(request, "accounts/form.html", {
            "form": form, "title": "Create an account", "next": target,
        })


class SignInView(LoginView):
    http_method_names = ["get", "post"]
    authentication_form = LoginForm
    template_name = "accounts/form.html"
    extra_context = {"title": "Sign in"}
    redirect_authenticated_user = True

    def dispatch(self, request, *args, **kwargs):
        if request.method.lower() not in self.http_method_names:
            response = self.http_method_not_allowed(request, *args, **kwargs)
            add_never_cache_headers(response)
            return response
        return super().dispatch(request, *args, **kwargs)

    def get_redirect_url(self):
        return next_page(self.request)

    def get_default_redirect_url(self):
        return account_home(self.request.user)


class SignOutView(LogoutView):
    http_method_names = ["post"]

    def get_success_url(self):
        return reverse("catalog:storefront")

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.success(request, "You’re signed out.")
        return response


class ProfileView(LoginRequiredMixin, View):
    http_method_names = ["get", "post"]

    def get(self, request):
        return self.show_form(request, ProfileForm(request.user))

    def post(self, request):
        request.sensitive_post_parameters = "__ALL__"
        account = User.objects.get(pk=request.user.pk)
        form = ProfileForm(account, request.POST)
        if not form.is_valid():
            return self.show_form(request, form)

        account.first_name = form.cleaned_data["first_name"]
        account.save(update_fields=["first_name"])

        new_email = form.cleaned_data["email"]
        if new_email == account.email:
            messages.success(request, "Profile updated.")
        else:
            send_email_confirmation(request, account, new_email)
            messages.success(request, "Check your new email address for a confirmation link.")
        return redirect("accounts:profile")

    def show_form(self, request, form):
        return render(request, "accounts/form.html", {"form": form, "title": "Account settings"})
