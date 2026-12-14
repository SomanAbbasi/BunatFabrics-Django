from decimal import Decimal

from django.core.validators import MaxLengthValidator, MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models.functions import Lower


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True, validators=[
        RegexValidator(r"\A[a-z0-9]+(?:-[a-z0-9]+)*\Z", "Use lowercase letters, numbers, and single hyphens.")
    ])
    description = models.TextField(blank=True, validators=[MaxLengthValidator(5000)])
    cover_image = models.ImageField(upload_to="categories/", max_length=200, blank=True)
    is_active = models.BooleanField("Visible", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"
        constraints = [models.UniqueConstraint(Lower("name"), name="category_name_case_unique")]

    def __str__(self):
        return self.name


class Product(models.Model):
    class Unit(models.TextChoices):
        METER = "meter", "Meter"
        YARD = "yard", "Yard"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    category = models.ForeignKey(Category, related_name="products", on_delete=models.PROTECT)
    product_code = models.CharField(max_length=50, unique=True, validators=[
        RegexValidator(r"\A[A-Z0-9][A-Z0-9_-]*\Z", "Use letters, numbers, hyphens, or underscores.")
    ])
    title = models.CharField(max_length=150)
    description = models.TextField(validators=[MaxLengthValidator(5000)])
    composition = models.CharField(max_length=100, blank=True)
    width_inch = models.DecimalField(
        "Width (inches)", max_digits=5, decimal_places=1, blank=True, null=True,
        validators=[MinValueValidator(Decimal("0.1"))],
    )
    weight_gsm = models.PositiveIntegerField(
        "Weight (GSM)", blank=True, null=True,
        validators=[MinValueValidator(1), MaxValueValidator(65535)],
    )
    unit = models.CharField(max_length=5, choices=Unit, default=Unit.METER)
    price_pkr = models.DecimalField("Price (PKR)", max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    status = models.CharField(max_length=9, choices=Status, default=Status.DRAFT)

    class Meta:
        ordering = ["title", "pk"]

    def __str__(self):
        return self.title


class ProductImage(models.Model):
    product = models.ForeignKey(Product, related_name="images", on_delete=models.CASCADE)
    file = models.ImageField(upload_to="swatches/", max_length=200)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return self.file.name


def published_products():
    return Product.objects.filter(status=Product.Status.PUBLISHED, category__is_active=True)
