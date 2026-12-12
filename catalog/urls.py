from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.storefront, name="storefront"),
    path("fabrics/<int:pk>/", views.product_detail, name="product_detail"),
]
