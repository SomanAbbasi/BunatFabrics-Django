from django.urls import path

from . import security_views, views

app_name = "accounts"

urlpatterns = [
    path("signup/", views.SignupView.as_view(), name="signup"),
    path("login/", views.SignInView.as_view(), name="login"),
    path("logout/", views.SignOutView.as_view(), name="logout"),
    path("settings/", views.ProfileView.as_view(), name="profile"),
    path("settings/password/", security_views.ChangePasswordView.as_view(), name="change_password"),
    path("settings/email/<str:token>/", security_views.VerifyEmailView.as_view(), name="verify_email"),
    path("forgot-password/", security_views.ForgotPasswordView.as_view(), name="forgot_password"),
    path("reset-password/<str:uid>/<str:token>/", security_views.ResetPasswordView.as_view(), name="reset_password"),
]
