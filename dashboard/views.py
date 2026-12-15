from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from accounts.permissions import require_staff
from config.search import search_fields
from orders.fulfillment import change_status, next_statuses
from orders.models import Order, OrderItem

from .forms import OrderFilters, StatusForm


class OverviewView(LoginRequiredMixin, View):
    http_method_names = ["get", "head"]

    def get(self, request):
        require_staff(request.user)
        periods = ("7", "30", "90")
        period = request.GET.get("period", "30")
        if period not in periods:
            period = "30"
        today = datetime.now(ZoneInfo(settings.TIME_ZONE)).date()
        start_date = today - timedelta(days=int(period) - 1)
        orders = Order.objects.filter(created_at__date__range=(start_date, today))
        delivered_orders = orders.filter(status=Order.Status.DELIVERED)
        delivered_items = OrderItem.objects.filter(order__in=delivered_orders)
        revenue = sum((item.line_total for item in delivered_items), Decimal("0.00"))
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
            "recent_orders": Order.objects.all()[:5],
        })


class OrderListView(LoginRequiredMixin, View):
    http_method_names = ["get", "head"]

    def get(self, request):
        require_staff(request.user)
        filters = OrderFilters(request.GET)
        orders = Order.objects.all()
        if filters.is_valid():
            orders = self.filter_orders(orders, filters.cleaned_data)
        page = Paginator(orders, 20).get_page(request.GET.get("page"))
        return render(request, "dashboard/orders.html", {"page": page, "filters": filters})

    def filter_orders(self, orders, data):
        if data["q"]:
            orders = orders.filter(pk__in=self.search_ids(orders, data["q"]))
        if data["status"]:
            orders = orders.filter(status=data["status"])
        if data["status"] == Order.Status.PENDING:
            orders = orders.order_by("created_at", "pk")
        if data["date"]:
            orders = orders.filter(created_at__date=data["date"])
        return orders

    def search_ids(self, orders, query):
        fields = ("delivery_name", "customer__first_name", "customer__last_name", "customer__email")
        matching_ids = search_fields(orders, query, fields)
        reference = query.upper().removeprefix("BNT-")
        if reference.isascii() and reference.isdecimal() and len(reference) <= 18:
            matching_ids.add(int(reference))
        return matching_ids


class OrderDetailView(LoginRequiredMixin, View):
    http_method_names = ["get", "post"]

    def get(self, request, pk):
        require_staff(request.user)
        order = self.get_order(pk)
        return self.show_order(request, order, self.status_form(order))

    def post(self, request, pk):
        require_staff(request.user)
        order = self.get_order(pk)
        if request.POST.get("expected") == order.status:
            form = self.status_form(order, request.POST)
            if not form.is_valid():
                return self.show_order(request, order, form)
            if change_status(order.pk, request.user, form.cleaned_data):
                messages.success(request, "Order status updated.")
                return redirect("dashboard:order_detail", pk=pk)
        messages.error(request, "This order has already changed. Review its current status.")
        return redirect("dashboard:order_detail", pk=pk)

    def get_order(self, pk):
        return get_object_or_404(Order, pk=pk)

    def status_form(self, order, data=None):
        form = StatusForm(data, initial={
            "expected": order.status,
            "tracking_number": order.tracking_number,
            "dispatch_notes": order.dispatch_notes,
        })
        form.fields["status"].choices = [("", "Choose a status")] + next_statuses(order.status)
        return form

    def show_order(self, request, order, form):
        return render(request, "dashboard/order.html", {
            "order": order, "form": form, "can_update": bool(next_statuses(order.status)),
        })
