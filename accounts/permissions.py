from django.core.exceptions import PermissionDenied


def require_staff(user):
    if not user.is_staff:
        raise PermissionDenied("Staff access is required.")


def require_customer(user):
    if user.is_staff:
        raise PermissionDenied("Sign in with a customer account to place or view orders.")
