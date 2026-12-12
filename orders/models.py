from decimal import Decimal

from django.conf import settings
from django.db import models

from catalog.models import Product


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        PROCESSING = "processing", "Processing"
        DISPATCHED = "dispatched", "Dispatched"
        DELIVERED = "delivered", "Delivered"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    class Payment(models.TextChoices):
        BANK = "bank", "Bank transfer"
        COD = "cod", "Cash on delivery"

    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    checkout_key = models.UUIDField(unique=True, editable=False)
    delivery_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=21)
    address = models.CharField(max_length=500)
    city = models.CharField(max_length=80)
    payment_method = models.CharField(max_length=4, choices=Payment)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    tracking_number = models.CharField(max_length=120, blank=True)
    dispatch_notes = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    @property
    def number(self):
        return f"BNT-{self.pk:05d}"

    @property
    def subtotal_pkr(self):
        return sum((item.line_total for item in self.items.all()), Decimal("0.00"))

    def __str__(self):
        return self.number


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL)
    product_code = models.CharField(max_length=50)
    title = models.CharField(max_length=150)
    unit = models.CharField(max_length=5, choices=Product.Unit)
    unit_price_pkr = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField()

    class Meta:
        ordering = ["pk"]

    @property
    def line_total(self):
        return self.unit_price_pkr * self.quantity


class StatusChange(models.Model):
    order = models.ForeignKey(Order, related_name="history", on_delete=models.CASCADE)
    old_status = models.CharField(max_length=10, choices=Order.Status)
    new_status = models.CharField(max_length=10, choices=Order.Status)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    staff_name = models.CharField(max_length=254)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
