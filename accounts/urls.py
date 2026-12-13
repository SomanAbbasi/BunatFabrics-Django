from django.urls import path

from . import security_views, views

app_name = "accounts"

urlpatterns = [
    path("signup/", views.signup, name="signup"),
    path("login/", views.sign_in, name="login"),
    path("logout/", views.sign_out, name="logout"),
    path("settings/", views.profile, name="profile"),
    path("settings/password/", security_views.change_password, name="change_password"),
    path("settings/email/<str:token>/", security_views.verify_email, name="verify_email"),
    path("forgot-password/", security_views.forgot_password, name="forgot_password"),
    path("reset-password/<str:uid>/<str:token>/", security_views.reset_password, name="reset_password"),
]
