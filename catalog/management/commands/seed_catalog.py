import json
from pathlib import Path

from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.models import Category, Product, ProductImage


class Command(BaseCommand):
    help = "Import the starter fabric catalog and swatches."

    def handle(self, *args, **options):
        folder = Path(__file__).resolve().parents[2] / "starter"
        data = json.loads((folder / "catalog.json").read_text())
        uploaded_files = []
        try:
            with transaction.atomic():
                created = self.import_catalog(data, folder, uploaded_files)
        except Exception as error:
            for name in uploaded_files:
                default_storage.delete(name)
            raise CommandError(f"Could not import the starter catalog: {error}") from error

        self.stdout.write(self.style.SUCCESS(f"Created {created} products. Existing products were kept."))

    def import_catalog(self, data, folder, uploaded_files):
        categories = {}
        for row in data["categories"]:
            category, _ = Category.objects.get_or_create(
                slug=row["slug"],
                defaults={
                    "name": row["name"],
                    "description": row["description"],
                    "is_active": row["is_active"] == "1",
                },
            )
            categories[category.slug] = category

        created = 0
        for row in data["products"]:
            product, added = Product.objects.get_or_create(
                product_code=row["product_code"],
                defaults={
                    "category": categories[row["category_slug"]],
                    "title": row["title"],
                    "description": row["description"],
                    "price_pkr": row["price_pkr"],
                    "unit": row["unit"],
                    "status": row["status"],
                    "composition": row["composition"],
                    "width_inch": row["width_inch"] or None,
                    "weight_gsm": row["weight_gsm"] or None,
                },
            )
            if added:
                image = ProductImage(product=product)
                with (folder / "swatches" / row["image"]).open("rb") as swatch:
                    image.file.save(row["image"], File(swatch), save=False)
                uploaded_files.append(image.file.name)
                image.save()
                created += 1
        return created
