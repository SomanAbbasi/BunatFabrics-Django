from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import OperationalError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from catalog.models import published_products

from .cart import (
    CHECKOUT_KEY, MAX_QUANTITY, cart_lines, checkout_key, clear_cart, quote_for, read_cart, save_cart, subtotal,
)
from .forms import CheckoutForm, QuantityForm
from .models import Order, OrderItem


def customer_required(view):
    @login_required
    @wraps(view)
    def checked(request, *args, **kwargs):
        if request.user.is_staff:
            raise PermissionDenied("Sign in with a customer account to place or view orders.")
        return view(request, *args, **kwargs)

    return checked


@require_safe
def cart(request):
    lines = cart_lines(request.session, prune=True)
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
    if request.POST.get("action") == "remove":
        if key in items:
            del items[key]
            save_cart(request.session, items)
    elif key in items:
        form = QuantityForm(request.POST)
        if form.is_valid():
            items[key] = form.cleaned_data["quantity"]
            save_cart(request.session, items)
        else:
            messages.error(request, form.errors["quantity"][0])
    return redirect("orders:cart")


def create_order(customer, session, data):
    with transaction.atomic():
        order = customer.orders.filter(checkout_key=data["checkout_key"]).first()
        if order:
            return order
        if str(data["checkout_key"]) != session.get(CHECKOUT_KEY):
            return None

        lines = cart_lines(session)
        if not lines or not constant_time_compare(data["quote"], quote_for(lines)):
            return None

        order = Order.objects.create(
            customer=customer,
            checkout_key=data["checkout_key"],
            delivery_name=customer.get_full_name() or customer.email[:150],
            phone=data["phone"],
            address=data["address"],
            city=data["city"],
            payment_method=data["payment_method"],
            subtotal_pkr=subtotal(lines),
        )
        OrderItem.objects.bulk_create([
            OrderItem(
                order=order, product=line.product, product_code=line.product.product_code,
                title=line.product.title, unit=line.product.unit, unit_price_pkr=line.product.price_pkr,
                quantity=line.quantity,
            )
            for line in lines
        ])
        return order


@customer_required
@require_http_methods(["GET", "POST"])
def checkout(request):
    posted = request.method == "POST"
    if posted:
        form = CheckoutForm(request.POST)
        if form.is_valid():
            try:
                order = create_order(request.user, request.session, form.cleaned_data)
            except OperationalError:
                messages.error(request, "The order could not be saved. Try again.")
            else:
                if order:
                    if str(order.checkout_key) == request.session.get(CHECKOUT_KEY):
                        clear_cart(request.session)
                    return redirect("orders:success", pk=order.pk)
                messages.error(request, "Your cart changed. Review your order and submit again.")
                return redirect("orders:checkout")

    lines = cart_lines(request.session, prune=True)
    if not lines:
        messages.error(request, "Add a fabric before checking out.")
        return redirect("orders:cart")
    if not posted:
        form = CheckoutForm(initial={"checkout_key": checkout_key(request.session), "quote": quote_for(lines)})
    return render(request, "orders/checkout.html", {
        "form": form, "lines": lines, "subtotal": subtotal(lines),
    })


@customer_required
@require_safe
def order_list(request):
    page = Paginator(request.user.orders.all(), 10).get_page(request.GET.get("page"))
    return render(request, "orders/list.html", {"page": page})


@customer_required
@require_safe
def order_detail(request, pk):
    order = get_object_or_404(request.user.orders.prefetch_related("items", "history"), pk=pk)
    return render(request, "orders/detail.html", {"order": order})


@customer_required
@require_safe
def success(request, pk):
    order = get_object_or_404(request.user.orders.prefetch_related("items"), pk=pk)
    return render(request, "orders/detail.html", {"order": order, "placed": True})
