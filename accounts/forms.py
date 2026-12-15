from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import User


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        label="Email", max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "username"}),
    )
    error_messages = {
        "invalid_login": "The email or password is incorrect.",
        "inactive": "This account is inactive.",
    }


def available_email(email, user=None):
    accounts = User.objects.filter(email__iexact=email)
    if user is not None:
        accounts = accounts.exclude(pk=user.pk)
    if accounts.exists():
        raise forms.ValidationError("An account already uses this email address.")
    return email.lower()


class SignupForm(UserCreationForm):
    first_name = forms.CharField(label="Name", max_length=150)

    class Meta:
        model = User
        fields = ("first_name", "email")

    def clean_email(self):
        return available_email(self.cleaned_data["email"])


class ProfileForm(forms.Form):
    first_name = forms.CharField(label="Name", max_length=150)
    email = forms.EmailField(label="Email address", max_length=254)
    current_password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"})
    )

    def __init__(self, user, data=None):
        self.user = user
        initial = {"first_name": user.first_name, "email": user.email}
        super().__init__(data, initial=initial)

    def clean_email(self):
        return available_email(self.cleaned_data["email"], self.user)

    def clean_current_password(self):
        password = self.cleaned_data["current_password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("Enter your current password.")
        return password
