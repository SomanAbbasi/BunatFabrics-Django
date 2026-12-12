from datetime import date, timedelta
from io import BytesIO
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.timezone import localtime, now
from PIL import Image

from catalog.models import Category, Product
from orders.models import Order, OrderItem, StatusChange


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.staff = users.create_user(email="staff@example.com", is_staff=True, first_name="Staff")
        cls.customer = users.create_user(email="buyer@example.com", first_name="Buyer")
        cls.order = Order.objects.create(
            customer=cls.customer, checkout_key=uuid4(), delivery_name="Fabric Buyer",
            phone="03001234567", address="Street 5, Area 10", city="Karachi", payment_method=Order.Payment.BANK,
        )
        cls.category = Category.objects.create(name="Silk", slug="silk")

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

        for previous, status in (
            (Order.Status.CONFIRMED, Order.Status.PROCESSING),
            (Order.Status.PROCESSING, Order.Status.DISPATCHED),
        ):
            self.client.post(detail, {
                "expected": previous, "status": status,
                "tracking_number": "Cargo #55", "dispatch_notes": "Call before collection.",
            })

        self.client.force_login(self.customer)
        tracking = self.client.get(reverse("orders:detail", args=[self.order.pk]))
        self.assertContains(tracking, "Dispatched")
        self.assertContains(tracking, "Cargo #55")

    def test_swatches_can_be_added_and_removed(self):
        self.client.force_login(self.staff)
        data = {
            "category": self.category.pk, "product_code": "silk-1", "title": "Silk",
            "description": "Smooth fabric.", "unit": "meter", "price_pkr": "25.00", "status": "published",
        }
        image_data = BytesIO()
        Image.new("RGB", (10, 10), "green").save(image_data, format="PNG")
        add_url = reverse("dashboard:product_add")

        with TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            invalid = SimpleUploadedFile("fabric.png", b"invalid", content_type="image/png")
            response = self.client.post(add_url, {**data, "swatches": [invalid]})
            self.assertContains(response, "Upload a valid image")
            self.assertFalse(Product.objects.exists())
            uploads = [
                SimpleUploadedFile(f"fabric-{i}.png", image_data.getvalue(), content_type="image/png")
                for i in range(2)
            ]
            self.assertRedirects(
                self.client.post(add_url, {**data, "swatches": uploads}), reverse("dashboard:products")
            )
            product = Product.objects.get(product_code="SILK-1")
            self.assertEqual(product.images.count(), 2)
            image = product.images.first()
            self.assertTrue(image.file.storage.exists(image.file.name))
            edit = reverse("dashboard:product_edit", args=[product.pk])
            self.assertContains(self.client.get(edit), "Current swatches")
            remove = reverse("dashboard:remove_image", args=[product.pk, image.pk])
            with self.captureOnCommitCallbacks(execute=True):
                self.assertRedirects(self.client.post(remove), edit)
            self.assertEqual(product.images.count(), 1)
            self.assertFalse(image.file.storage.exists(image.file.name))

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

    def test_fabric_search_matches_codes_and_combines_with_status(self):
        self.client.force_login(self.staff)
        Product.objects.create(
            category=self.category, product_code="BNT-D1", title="Sample roll",
            description="Sample fabric.", unit="meter", price_pkr="30.00", status=Product.Status.DRAFT,
        )
        url = reverse("dashboard:products")
        self.assertContains(self.client.get(url, {"q": "bnt-d1", "status": "draft"}), "Sample roll")
        self.assertNotContains(self.client.get(url, {"q": "bnt-d1", "status": "published"}), "Sample roll")
