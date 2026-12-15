from django.urls import path

from catalog import staff_views

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.OverviewView.as_view(), name="overview"),
    path("orders/", views.OrderListView.as_view(), name="orders"),
    path("orders/<int:pk>/", views.OrderDetailView.as_view(), name="order_detail"),
    path("categories/", staff_views.CategoryListView.as_view(), name="categories"),
    path("categories/add/", staff_views.CategoryEditView.as_view(), name="category_add"),
    path("categories/<int:pk>/", staff_views.CategoryEditView.as_view(), name="category_edit"),
    path("products/", staff_views.ProductListView.as_view(), name="products"),
    path("products/add/", staff_views.ProductEditView.as_view(), name="product_add"),
    path("products/<int:pk>/", staff_views.ProductEditView.as_view(), name="product_edit"),
    path("products/<int:pk>/images/<int:image_pk>/remove/", staff_views.RemoveImageView.as_view(), name="remove_image"),
]
