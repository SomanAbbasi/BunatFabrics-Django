from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.StorefrontView.as_view(), name="storefront"),
    path("fabrics/<int:pk>/", views.ProductDetailView.as_view(), name="product_detail"),
]
