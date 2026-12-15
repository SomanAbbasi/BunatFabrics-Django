from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("cart/", views.CartView.as_view(), name="cart"),
    path("cart/add/<int:pk>/", views.AddToCartView.as_view(), name="add"),
    path("cart/update/<int:pk>/", views.UpdateCartView.as_view(), name="update"),
    path("checkout/", views.CheckoutView.as_view(), name="checkout"),
    path("checkout/success/<int:pk>/", views.OrderDetailView.as_view(), {"placed": True}, name="success"),
    path("orders/", views.OrderListView.as_view(), name="list"),
    path("orders/<int:pk>/", views.OrderDetailView.as_view(), name="detail"),
]
