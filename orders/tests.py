from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product

from .cart import MAX_QUANTITY
from .models import Order


class CheckoutTests(TestCase):
    password = "example-password-1"

    @classmethod
    def setUpTestData(cls):
        cls.customer = get_user_model().objects.create_user(
            email=f"{uuid4()}@example.test", password=cls.password, first_name="Fabric Buyer"
        )
        cls.category = Category.objects.create(name="Silk", slug="silk")
        cls.product = Product.objects.create(
            category=cls.category, product_code="BNT-01", title="Soft Silk",
            description="Soft fabric.", price_pkr="12.35", status=Product.Status.PUBLISHED,
        )

    def add_fabric(self):
        return self.client.post(reverse("orders:add", args=[self.product.pk]), {"quantity": 3})

    def checkout_data(self):
        form = self.client.get(reverse("orders:checkout")).context["form"]
        return {
            "phone": "+92 300 1234567",
            "address": "Street 5, Area 10",
            "city": "Karachi",
            "payment_method": Order.Payment.COD,
            "checkout_key": form.initial["checkout_key"],
            "quote": form.initial["quote"],
        }

    def test_storefront_hides_unavailable_fabrics(self):
        url = reverse("catalog:storefront")
        detail = reverse("catalog:product_detail", args=[self.product.pk])
        self.assertContains(self.client.get(url, {"q": "soft silk"}), self.product.title)
        self.product.status = Product.Status.DRAFT
        self.product.save()
        self.assertNotContains(self.client.get(url), self.product.title)
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.product.status = Product.Status.PUBLISHED
        self.product.save()
        self.category.is_active = False
        self.category.save()
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.assertEqual(self.add_fabric().status_code, 404)

    def test_guest_cart_survives_sign_in_and_checkout_is_idempotent(self):
        self.assertRedirects(self.add_fabric(), reverse("orders:cart"))
        self.assertRedirects(
            self.client.get(reverse("orders:checkout")),
            f"{reverse('accounts:login')}?next={reverse('orders:checkout')}",
        )
        self.assertRedirects(self.client.post(reverse("accounts:login"), {
            "username": self.customer.email.upper(), "password": self.password,
            "next": reverse("orders:checkout"),
        }), reverse("orders:checkout"))
        data = self.checkout_data()
        first = self.client.post(reverse("orders:checkout"), data)
        order = Order.objects.get()
        success = reverse("orders:success", args=[order.pk])
        self.assertRedirects(first, success)
        self.assertRedirects(self.client.post(reverse("orders:checkout"), data), success)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(order.subtotal_pkr, Decimal("37.05"))
        self.assertEqual(order.items.get().quantity, 3)
        self.assertNotIn("cart", self.client.session)

        Product.objects.filter(pk=self.product.pk).update(title="Renamed", price_pkr="20.00")
        self.assertContains(self.client.get(success), "Soft Silk")
        self.assertContains(self.client.get(success), "37.05")
        other = get_user_model().objects.create_user(email=f"{uuid4()}@example.test")
        self.client.force_login(other)
        self.assertEqual(self.client.get(success).status_code, 404)
        self.assertEqual(self.client.get(reverse("orders:detail", args=[order.pk])).status_code, 404)

    def test_checkout_rejects_a_stale_price(self):
        self.client.force_login(self.customer)
        self.add_fabric()
        data = self.checkout_data()
        Product.objects.filter(pk=self.product.pk).update(price_pkr="23.00")
        response = self.client.post(reverse("orders:checkout"), data, follow=True)
        self.assertContains(response, "Your cart changed")
        self.assertContains(response, "69.00")
        self.assertFalse(Order.objects.exists())

    def test_checkout_requires_review_when_fabric_changes_at_same_price(self):
        self.client.force_login(self.customer)
        self.add_fabric()
        data = self.checkout_data()
        Product.objects.filter(pk=self.product.pk).update(title="Blue Silk", product_code="BLUE-01")
        response = self.client.post(reverse("orders:checkout"), data, follow=True)
        self.assertContains(response, "Your cart changed")
        self.assertContains(response, "Blue Silk")
        self.assertContains(response, "BLUE-01")
        self.assertFalse(Order.objects.exists())

    def test_large_order_totals_remain_exact_after_saving(self):
        self.client.force_login(self.customer)
        Product.objects.filter(pk=self.product.pk).update(price_pkr="9999999999.99")
        self.client.post(reverse("orders:add", args=[self.product.pk]), {"quantity": MAX_QUANTITY})
        self.client.post(reverse("orders:checkout"), self.checkout_data())
        self.assertEqual(Order.objects.get().subtotal_pkr, Decimal("9999999999990000.00"))
