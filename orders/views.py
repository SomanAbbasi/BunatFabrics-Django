from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import OperationalError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from accounts.permissions import require_customer
from catalog.models import published_products

from .cart import (
    CHECKOUT_KEY, MAX_QUANTITY, cart_lines, checkout_key, clear_cart, quote_for, read_cart, save_cart, subtotal,
)
from .checkout import place_order
from .forms import CheckoutForm, QuantityForm


@require_safe
def cart(request):
    lines = cart_lines(request.session, remove_unavailable=True)
    return render(request, "orders/cart.html", {
        "lines": lines, "subtotal": subtotal(lines), "max_quantity": MAX_QUANTITY,
    })


@require_POST
def add_to_cart(request, pk):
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


@require_POST
def update_cart(request, pk):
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


@login_required
@require_http_methods(["GET", "POST"])
def checkout(request):
    require_customer(request.user)
    form = CheckoutForm(request.POST) if request.method == "POST" else None
    if form is not None and form.is_valid():
        try:
            order = place_order(request.user, request.session, form.cleaned_data)
        except OperationalError:
            messages.error(request, "The order could not be saved. Try again.")
        else:
            if order is None:
                messages.error(request, "Your cart changed. Review your order and submit again.")
                return redirect("orders:checkout")

            if str(order.checkout_key) == request.session.get(CHECKOUT_KEY):
                clear_cart(request.session)
            return redirect("orders:success", pk=order.pk)

    lines = cart_lines(request.session, remove_unavailable=True)
    if not lines:
        messages.error(request, "Add a fabric before checking out.")
        return redirect("orders:cart")
    if form is None:
        form = CheckoutForm(initial={"checkout_key": checkout_key(request.session), "quote": quote_for(lines)})
    return render(request, "orders/checkout.html", {
        "form": form, "lines": lines, "subtotal": subtotal(lines),
    })


@login_required
@require_safe
def order_list(request):
    require_customer(request.user)
    page = Paginator(request.user.orders.prefetch_related("items"), 10).get_page(request.GET.get("page"))
    return render(request, "orders/list.html", {"page": page})


@login_required
@require_safe
def order_detail(request, pk, placed=False):
    require_customer(request.user)
    orders = request.user.orders.prefetch_related("items", "history")
    order = get_object_or_404(orders, pk=pk)
    return render(request, "orders/detail.html", {"order": order, "placed": placed})
