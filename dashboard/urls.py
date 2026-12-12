from django.urls import path

from catalog import staff_views

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.overview, name="overview"),
    path("orders/", views.order_list, name="orders"),
    path("orders/<int:pk>/", views.order_detail, name="order_detail"),
    path("categories/", staff_views.category_list, name="categories"),
    path("categories/add/", staff_views.category_edit, name="category_add"),
    path("categories/<int:pk>/", staff_views.category_edit, name="category_edit"),
    path("products/", staff_views.product_list, name="products"),
    path("products/add/", staff_views.product_edit, name="product_add"),
    path("products/<int:pk>/", staff_views.product_edit, name="product_edit"),
    path("products/<int:pk>/images/<int:image_pk>/remove/", staff_views.remove_image, name="remove_image"),
]
