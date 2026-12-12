from django.conf import settings
from django.http import Http404
from django.shortcuts import render


def not_found(request, exception=None):
    return render(request, "errors/page.html", {
        "code": 404, "title": "Page not found",
        "description": "This page may have moved, or the address may be incorrect.",
    }, status=404)


def forbidden(request, exception=None):
    return render(request, "errors/page.html", {
        "code": 403, "title": "Access restricted",
        "description": "Your account doesn’t have access to this page.",
    }, status=403)


def csrf_failed(request, reason=""):
    return render(request, "errors/page.html", {
        "code": 403, "title": "Your form expired",
        "description": "Reload the original page and submit the form again.",
    }, status=403)


class LocalNotFoundPage:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if settings.DEBUG and response.status_code == 404 and request.resolver_match is None:
            return not_found(request)
        return response

    def process_exception(self, request, exception):
        if settings.DEBUG and isinstance(exception, Http404):
            return not_found(request)
        return None
