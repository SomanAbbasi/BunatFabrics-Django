from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("cart/", views.cart, name="cart"),
    path("cart/add/<int:pk>/", views.add_to_cart, name="add"),
    path("cart/update/<int:pk>/", views.update_cart, name="update"),
    path("checkout/", views.checkout, name="checkout"),
    path("checkout/success/<int:pk>/", views.order_detail, {"placed": True}, name="success"),
    path("orders/", views.order_list, name="list"),
    path("orders/<int:pk>/", views.order_detail, name="detail"),
]
