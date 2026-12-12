from datetime import timedelta
from decimal import Decimal
from functools import wraps
from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from catalog.models import Category, Product, ProductImage
from orders.fulfillment import change_status, next_statuses
from orders.models import Order, OrderItem

from .forms import (
    IMAGE_EXTENSIONS, MAX_IMAGES, CategoryForm, OrderFilters, ProductFilters, ProductForm, StatusForm,
)


def staff_required(view):
    @login_required
    @wraps(view)
    def checked(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied("Staff access is required.")
        return view(request, *args, **kwargs)

    return checked


@staff_required
@require_safe
def overview(request):
    periods = ("7", "30", "90")
    period = request.GET.get("period", "30")
    if period not in periods:
        period = "30"
    today = timezone.localdate()
    start_date = today - timedelta(days=int(period) - 1)
    orders = Order.objects.filter(created_at__date__range=(start_date, today))
    delivered = Q(status=Order.Status.DELIVERED)
    stats = orders.aggregate(
        received=Count("pk"),
        delivered=Count("pk", filter=delivered),
    )
    delivered_items = OrderItem.objects.filter(order__in=orders.filter(delivered)).values_list(
        "unit_price_pkr", "quantity"
    )
    stats["revenue"] = sum((price * quantity for price, quantity in delivered_items.iterator()), Decimal("0.00"))
    pending = Order.objects.filter(status=Order.Status.PENDING).order_by("created_at", "pk")
    return render(request, "dashboard/overview.html", {
        "period": period,
        "periods": periods,
        "stats": stats,
        "pending_count": pending.count(),
        "pending_orders": pending[:5],
        "recent_orders": Order.objects.prefetch_related("items")[:5],
    })


@staff_required
@require_safe
def order_list(request):
    filters = OrderFilters(request.GET)
    orders = Order.objects.prefetch_related("items")
    if filters.is_valid():
        data = filters.cleaned_data
        query = data["q"]
        if query:
            matches = (
                Q(delivery_name__icontains=query) | Q(customer__first_name__icontains=query)
                | Q(customer__last_name__icontains=query) | Q(customer__email__icontains=query)
            )
            reference = query.upper().removeprefix("BNT-")
            if reference.isascii() and reference.isdecimal() and len(reference) <= 18:
                matches |= Q(pk=int(reference))
            orders = orders.filter(matches)
        if data["status"]:
            orders = orders.filter(status=data["status"])
            if data["status"] == Order.Status.PENDING:
                orders = orders.order_by("created_at", "pk")
        if data["date"]:
            orders = orders.filter(created_at__date=data["date"])
    page = Paginator(orders, 20).get_page(request.GET.get("page"))
    return render(request, "dashboard/orders.html", {"page": page, "filters": filters})


@staff_required
@require_http_methods(["GET", "POST"])
def order_detail(request, pk):
    order = get_object_or_404(Order.objects.select_related("customer").prefetch_related("items", "history"), pk=pk)
    choices = next_statuses(order.status)
    initial = {
        "expected": order.status, "tracking_number": order.tracking_number,
        "dispatch_notes": order.dispatch_notes,
    }

    if request.method == "POST":
        expected = request.POST.get("expected")
        form = StatusForm(request.POST, status_choices=next_statuses(expected))
        if expected != order.status:
            messages.error(request, "This order has already changed. Review its current status.")
            return redirect("dashboard:order_detail", pk=pk)
        if form.is_valid():
            if change_status(order.pk, request.user, form.cleaned_data):
                messages.success(request, "Order status updated.")
            else:
                messages.error(request, "This order has already changed. Review its current status.")
            return redirect("dashboard:order_detail", pk=pk)
    else:
        form = StatusForm(initial=initial, status_choices=choices)

    return render(request, "dashboard/order.html", {
        "order": order, "form": form, "can_update": bool(choices),
    })


@staff_required
@require_safe
def category_list(request):
    categories = Category.objects.annotate(product_count=Count("products"))
    page = Paginator(categories, 20).get_page(request.GET.get("page"))
    return render(request, "dashboard/categories.html", {"page": page})


@staff_required
@require_http_methods(["GET", "POST"])
def category_edit(request, pk=None):
    category = get_object_or_404(Category, pk=pk) if pk is not None else None
    form = CategoryForm(request.POST if request.method == "POST" else None, instance=category)
    if form.is_valid():
        try:
            form.save()
        except IntegrityError:
            form.add_error(None, "That category name or slug is already in use.")
        else:
            messages.success(request, "Category saved.")
            return redirect("dashboard:categories")

    return render(request, "dashboard/catalog_form.html", {
        "form": form, "title": "Edit category" if category else "Add category",
        "back_url": "dashboard:categories",
    })


@staff_required
@require_safe
def product_list(request):
    filters = ProductFilters(request.GET)
    products = Product.objects.select_related("category").order_by("-pk")
    if filters.is_valid():
        query = filters.cleaned_data["q"]
        status = filters.cleaned_data["status"]
        if query:
            products = products.filter(
                Q(title__icontains=query) | Q(product_code__icontains=query)
                | Q(category__name__icontains=query)
            )
        if status:
            products = products.filter(status=status)
    page = Paginator(products, 20).get_page(request.GET.get("page"))
    return render(request, "dashboard/products.html", {"page": page, "filters": filters})


def save_product(form):
    uploaded_files = []
    product = form.save(commit=False)
    try:
        with transaction.atomic():
            swatches = form.cleaned_data["swatches"]
            existing = product.images.count() if product.pk is not None else 0
            if existing + len(swatches) > MAX_IMAGES:
                raise ValidationError(f"A fabric can have up to {MAX_IMAGES} swatches.")
            product.save()
            for swatch in swatches:
                image = ProductImage(product=product)
                extension = IMAGE_EXTENSIONS[swatch.image.format]
                image.file.save(f"{uuid4().hex}.{extension}", swatch, save=False)
                uploaded_files.append(image.file.name)
                image.save()
    except Exception:
        for name in uploaded_files:
            default_storage.delete(name)
        raise


@staff_required
@require_http_methods(["GET", "POST"])
def product_edit(request, pk=None):
    product = get_object_or_404(Product, pk=pk) if pk is not None else None
    posted = request.method == "POST"
    form = ProductForm(request.POST if posted else None, request.FILES if posted else None, instance=product)
    if form.is_valid():
        try:
            save_product(form)
        except ValidationError as error:
            form.add_error("swatches", error)
        except IntegrityError:
            form.add_error(None, "The code is already in use or the category changed. Review the form.")
        except OSError:
            form.add_error("swatches", "Could not save the swatches. Try again.")
        else:
            messages.success(request, "Fabric saved.")
            return redirect("dashboard:products")

    return render(request, "dashboard/catalog_form.html", {
        "form": form, "product": product, "swatches": list(product.images.all()) if product else [],
        "title": "Edit fabric" if product else "Add fabric",
        "back_url": "dashboard:products",
    })


@staff_required
@require_POST
def remove_image(request, pk, image_pk):
    with transaction.atomic():
        image = get_object_or_404(ProductImage, pk=image_pk, product_id=pk)
        file = image.file
        image.delete()
        transaction.on_commit(lambda: file.delete(save=False), robust=True)
    messages.success(request, "Swatch removed.")
    return redirect("dashboard:product_edit", pk=pk)
