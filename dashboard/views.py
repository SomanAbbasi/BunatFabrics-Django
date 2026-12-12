from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_safe

from accounts.permissions import require_staff
from orders.fulfillment import change_status, next_statuses
from orders.models import Order, OrderItem

from .forms import OrderFilters, StatusForm


@login_required
@require_safe
def overview(request):
    require_staff(request.user)
    periods = ("7", "30", "90")
    period = request.GET.get("period", "30")
    if period not in periods:
        period = "30"
    today = timezone.localdate()
    start_date = today - timedelta(days=int(period) - 1)
    orders = Order.objects.filter(created_at__date__range=(start_date, today))
    delivered_orders = orders.filter(status=Order.Status.DELIVERED)
    delivered_items = OrderItem.objects.filter(order__in=delivered_orders)
    revenue = Decimal("0.00")
    for item in delivered_items.only("unit_price_pkr", "quantity").iterator():
        revenue += item.line_total
    stats = {
        "received": orders.count(),
        "delivered": delivered_orders.count(),
        "revenue": revenue,
    }
    pending = Order.objects.filter(status=Order.Status.PENDING).order_by("created_at", "pk")
    return render(request, "dashboard/overview.html", {
        "period": period,
        "periods": periods,
        "stats": stats,
        "pending_count": pending.count(),
        "pending_orders": pending[:5],
        "recent_orders": Order.objects.prefetch_related("items")[:5],
    })


@login_required
@require_safe
def order_list(request):
    require_staff(request.user)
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


@login_required
@require_http_methods(["GET", "POST"])
def order_detail(request, pk):
    require_staff(request.user)
    order = get_object_or_404(Order.objects.select_related("customer").prefetch_related("items", "history"), pk=pk)
    choices = next_statuses(order.status)
    initial = {
        "expected": order.status, "tracking_number": order.tracking_number,
        "dispatch_notes": order.dispatch_notes,
    }

    posted = request.method == "POST"
    if posted and request.POST.get("expected") != order.status:
        messages.error(request, "This order has already changed. Review its current status.")
        return redirect("dashboard:order_detail", pk=pk)

    form = StatusForm(request.POST if posted else None, initial=initial)
    form.fields["status"].choices = [("", "Choose a status")] + choices
    if form.is_valid():
        if change_status(order.pk, request.user, form.cleaned_data):
            messages.success(request, "Order status updated.")
        else:
            messages.error(request, "This order has already changed. Review its current status.")
        return redirect("dashboard:order_detail", pk=pk)

    return render(request, "dashboard/order.html", {
        "order": order, "form": form, "can_update": bool(choices),
    })
