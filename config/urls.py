from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

handler403 = "config.errors.forbidden"
handler404 = "config.errors.not_found"

urlpatterns = [
    path("admin/", include("dashboard.urls")),
    path("", include("catalog.urls")),
    path("", include("accounts.urls")),
    path("", include("orders.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
