from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from .models import Category, Product


class StaffCatalogTests(TestCase):
    def setUp(self):
        staff = get_user_model().objects.create_user(email="staff@example.com", is_staff=True)
        self.client.force_login(staff)

    def fabric_details(self, category):
        return {
            "category": category.pk,
            "product_code": "cotton-01",
            "title": "Cotton roll",
            "description": "Plain cotton fabric.",
            "unit": "meter",
            "price_pkr": "25.00",
            "status": "published",
        }

    def test_staff_can_add_the_first_fabric(self):
        storefront = reverse("catalog:storefront")
        add_category = reverse("dashboard:category_add")
        add_fabric = reverse("dashboard:product_add")

        self.assertContains(self.client.get(storefront), "No fabrics are available yet")
        self.assertRedirects(self.client.get(add_fabric), add_category)

        self.client.post(add_category, {"name": "Cotton", "slug": "cotton", "is_active": "on"})
        category = Category.objects.get(slug="cotton")
        self.assertRedirects(
            self.client.post(add_fabric, self.fabric_details(category)),
            reverse("dashboard:products"),
        )

        product = Product.objects.get(product_code="COTTON-01")
        detail = reverse("catalog:product_detail", args=[product.pk])
        self.assertContains(self.client.get(storefront), "Cotton roll")
        self.assertContains(self.client.get(detail), "Plain cotton fabric.")

    def test_fabric_search_combines_code_and_status(self):
        category = Category.objects.create(name="Cotton", slug="cotton")
        details = self.fabric_details(category)
        details["status"] = "draft"
        self.client.post(reverse("dashboard:product_add"), details)

        fabrics = reverse("dashboard:products")
        self.assertContains(self.client.get(fabrics, {"q": "cotton-01", "status": "draft"}), "Cotton roll")
        self.assertNotContains(self.client.get(fabrics, {"q": "cotton-01", "status": "published"}), "Cotton roll")

    def test_staff_can_add_and_remove_swatches(self):
        category = Category.objects.create(name="Cotton", slug="cotton")
        details = self.fabric_details(category)
        add_fabric = reverse("dashboard:product_add")

        with TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            invalid = SimpleUploadedFile("fabric.png", b"invalid", content_type="image/png")
            details["swatches"] = [invalid]
            self.assertContains(self.client.post(add_fabric, details), "Upload a valid image")
            self.assertFalse(Product.objects.exists())

            photo = BytesIO()
            Image.new("RGB", (10, 10), "green").save(photo, format="PNG")
            details["swatches"] = [
                SimpleUploadedFile("front.png", photo.getvalue(), content_type="image/png"),
                SimpleUploadedFile("back.png", photo.getvalue(), content_type="image/png"),
            ]
            self.assertRedirects(self.client.post(add_fabric, details), reverse("dashboard:products"))

            product = Product.objects.get(product_code="COTTON-01")
            self.assertEqual(product.images.count(), 2)
            swatch = product.images.first()
            self.assertTrue(swatch.file.storage.exists(swatch.file.name))

            edit = reverse("dashboard:product_edit", args=[product.pk])
            remove = reverse("dashboard:remove_image", args=[product.pk, swatch.pk])
            with self.captureOnCommitCallbacks(execute=True):
                self.assertRedirects(self.client.post(remove), edit)
            self.assertEqual(product.images.count(), 1)
            self.assertFalse(swatch.file.storage.exists(swatch.file.name))
