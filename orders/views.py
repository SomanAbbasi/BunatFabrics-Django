from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db import OperationalError
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from accounts.permissions import require_customer
from catalog.models import published_products

from .cart import (
    CHECKOUT_KEY, MAX_QUANTITY, cart_lines, checkout_key, clear_cart, quote_for, read_cart, save_cart, subtotal,
)
from .checkout import place_order
from .forms import CheckoutForm, QuantityForm


class CartView(View):
    http_method_names = ["get", "head"]

    def get(self, request):
        lines = cart_lines(request.session, remove_unavailable=True)
        return render(request, "orders/cart.html", {
            "lines": lines, "subtotal": subtotal(lines), "max_quantity": MAX_QUANTITY,
        })


class AddToCartView(View):
    http_method_names = ["post"]

    def post(self, request, pk):
        product = get_object_or_404(published_products(), pk=pk)
        form = QuantityForm(request.POST)
        if not form.is_valid():
            messages.error(request, form.errors["quantity"][0])
            return redirect("catalog:product_detail", pk=product.pk)

        items = read_cart(request.session)
        key = str(product.pk)
        quantity = items.get(key, 0) + form.cleaned_data["quantity"]
        if quantity > MAX_QUANTITY:
            messages.error(request, f"Maximum quantity per fabric is {MAX_QUANTITY:,}.")
            return redirect("orders:cart")
        items[key] = quantity
        save_cart(request.session, items)
        messages.success(request, f"{product.title} added to your cart.")
        return redirect("orders:cart")


class UpdateCartView(View):
    http_method_names = ["post"]

    def post(self, request, pk):
        items = read_cart(request.session)
        key = str(pk)
        if key not in items:
            return redirect("orders:cart")

        if request.POST.get("action") == "remove":
            del items[key]
        else:
            form = QuantityForm(request.POST)
            if not form.is_valid():
                messages.error(request, form.errors["quantity"][0])
                return redirect("orders:cart")
            items[key] = form.cleaned_data["quantity"]
        save_cart(request.session, items)
        return redirect("orders:cart")


class CheckoutView(LoginRequiredMixin, View):
    http_method_names = ["get", "post"]

    def get(self, request):
        require_customer(request.user)
        return self.show_checkout()

    def post(self, request):
        require_customer(request.user)
        form = CheckoutForm(request.POST)
        if not form.is_valid():
            return self.show_checkout(form)

        try:
            order = place_order(request.user, request.session, form.cleaned_data)
        except OperationalError:
            messages.error(request, "The order could not be saved. Try again.")
            return self.show_checkout(form)

        if order is None:
            messages.error(request, "Your cart changed. Review your order and submit again.")
            return redirect("orders:checkout")

        if str(order.checkout_key) == request.session.get(CHECKOUT_KEY):
            clear_cart(request.session)
        return redirect("orders:success", pk=order.pk)

    def show_checkout(self, form=None):
        request = self.request
        lines = cart_lines(request.session, remove_unavailable=True)
        if not lines:
            messages.error(request, "Add a fabric before checking out.")
            return redirect("orders:cart")
        if form is None:
            form = CheckoutForm(initial={"checkout_key": checkout_key(request.session), "quote": quote_for(lines)})
        return render(request, "orders/checkout.html", {
            "form": form, "lines": lines, "subtotal": subtotal(lines),
        })


class OrderListView(LoginRequiredMixin, View):
    http_method_names = ["get", "head"]

    def get(self, request):
        require_customer(request.user)
        page = Paginator(request.user.orders.all(), 10).get_page(request.GET.get("page"))
        return render(request, "orders/list.html", {"page": page})


class OrderDetailView(LoginRequiredMixin, View):
    http_method_names = ["get", "head"]

    def get(self, request, pk, placed=False):
        require_customer(request.user)
        orders = request.user.orders.all()
        order = get_object_or_404(orders, pk=pk)
        return render(request, "orders/detail.html", {"order": order, "placed": placed})
