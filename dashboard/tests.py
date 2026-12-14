from datetime import date, timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.timezone import localtime, now

from orders.models import Order, OrderItem, StatusChange


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.staff = users.create_user(email=f"{uuid4()}@example.test", is_staff=True, first_name="Staff")
        cls.customer = users.create_user(email=f"{uuid4()}@example.test", first_name="Buyer")
        cls.order = Order.objects.create(
            customer=cls.customer, checkout_key=uuid4(), delivery_name="Fabric Buyer",
            phone="03001234567", address="Street 5, Area 10", city="Karachi", payment_method=Order.Payment.BANK,
        )

    def test_staff_permissions_and_csrf(self):
        dashboard = reverse("dashboard:overview")
        self.assertRedirects(self.client.get(dashboard), f"{reverse('accounts:login')}?next={dashboard}")
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(dashboard).status_code, 403)
        self.assertEqual(self.client.post(reverse("dashboard:category_add")).status_code, 403)

        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.staff)
        self.assertContains(browser.get(dashboard), "Orders received")
        self.assertEqual(browser.post(reverse("dashboard:category_add")).status_code, 403)

    def test_order_search_filters_and_fulfillment(self):
        self.client.force_login(self.staff)
        listing = reverse("dashboard:orders")
        detail = reverse("dashboard:order_detail", args=[self.order.pk])
        self.assertContains(self.client.get(listing, {
            "q": self.order.number, "date": localtime(self.order.created_at).date().isoformat(),
        }), self.order.number)
        self.assertNotContains(self.client.get(listing, {"date": date(2000, 1, 1).isoformat()}), self.order.number)

        invalid = self.client.post(detail, {"expected": Order.Status.PENDING, "status": Order.Status.DELIVERED})
        self.assertContains(invalid, "Select a valid choice")
        self.assertFalse(StatusChange.objects.exists())
        confirmed = {"expected": Order.Status.PENDING, "status": Order.Status.CONFIRMED}
        self.assertRedirects(self.client.post(detail, confirmed), detail)
        stale = self.client.post(detail, confirmed, follow=True)
        self.assertContains(stale, "This order has already changed")
        self.assertEqual(StatusChange.objects.get().changed_by, self.staff)

        self.client.post(detail, {"expected": "confirmed", "status": "processing"})
        self.client.post(detail, {
            "expected": "processing",
            "status": "dispatched",
            "tracking_number": "Cargo #55",
            "dispatch_notes": "Call before collection.",
        })

        self.client.force_login(self.customer)
        tracking = self.client.get(reverse("orders:detail", args=[self.order.pk]))
        self.assertContains(tracking, "Dispatched")
        self.assertContains(tracking, "Cargo #55")

    def test_overview_counts_sales_by_period_and_shows_oldest_pending_first(self):
        self.client.force_login(self.staff)
        older_pending = Order.objects.create(
            customer=self.customer, checkout_key=uuid4(), delivery_name="Earlier Buyer",
            phone="03001234567", address="Street 6, Area 10", city="Karachi", payment_method=Order.Payment.COD,
        )
        Order.objects.filter(pk=older_pending.pk).update(created_at=now() - timedelta(days=10))
        delivered = Order.objects.create(
            customer=self.customer, checkout_key=uuid4(), delivery_name="Delivered Buyer",
            phone="03001234567", address="Street 7, Area 10", city="Karachi",
            payment_method=Order.Payment.COD, status=Order.Status.DELIVERED,
        )
        OrderItem.objects.create(
            order=delivered, product_code="SILK-01", title="Silk", unit="meter", unit_price_pkr="12.35", quantity=3,
        )
        response = self.client.get(reverse("dashboard:overview"), {"period": "7"})
        self.assertEqual(response.context["stats"]["received"], 2)
        self.assertEqual(response.context["stats"]["delivered"], 1)
        self.assertEqual(str(response.context["stats"]["revenue"]), "37.05")
        self.assertEqual(list(response.context["pending_orders"]), [older_pending, self.order])
        self.assertEqual(response.context["pending_count"], 2)
