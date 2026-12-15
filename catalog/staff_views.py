from functools import partial
from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from accounts.permissions import require_staff
from config.search import search_fields

from .forms import IMAGE_EXTENSIONS, MAX_IMAGES, CategoryForm, ProductFilters, ProductForm
from .models import Category, Product, ProductImage


class CategoryListView(LoginRequiredMixin, View):
    http_method_names = ["get", "head"]

    def get(self, request):
        require_staff(request.user)
        categories = Category.objects.order_by("name", "pk")
        page = Paginator(categories, 20).get_page(request.GET.get("page"))
        return render(request, "dashboard/categories.html", {"page": page})


class CategoryEditView(LoginRequiredMixin, View):
    http_method_names = ["get", "post"]

    def get(self, request, pk=None):
        require_staff(request.user)
        category = get_object_or_404(Category, pk=pk) if pk is not None else None
        cover_url = category.cover_image.url if category and category.cover_image else ""
        return self.show_form(request, CategoryForm(instance=category), pk, cover_url)

    def post(self, request, pk=None):
        require_staff(request.user)
        category = get_object_or_404(Category, pk=pk) if pk is not None else None
        cover_url = category.cover_image.url if category and category.cover_image else ""
        form = CategoryForm(request.POST, request.FILES, instance=category)
        if form.is_valid():
            try:
                self.save_category(form)
            except IntegrityError:
                form.add_error(None, "That category name or slug is already in use.")
            except OSError:
                form.add_error("cover_image", "Could not save the cover image. Try again.")
            else:
                messages.success(request, "Category saved.")
                return redirect("dashboard:categories")
        return self.show_form(request, form, pk, cover_url)

    def show_form(self, request, form, pk, cover_url):
        return render(request, "dashboard/catalog_form.html", {
            "form": form,
            "title": "Edit category" if pk is not None else "Add category",
            "cover_url": cover_url,
            "back_url": "dashboard:categories",
        })

    def save_category(self, form):
        category = form.save(commit=False)
        previous_image = ""
        uploaded_image = ""
        try:
            with transaction.atomic():
                if category.pk:
                    previous_image = get_object_or_404(Category, pk=category.pk).cover_image.name

                cover = form.cleaned_data["cover_image"]
                if "cover_image" not in form.changed_data:
                    category.cover_image = previous_image
                elif cover:
                    extension = IMAGE_EXTENSIONS[cover.image.format]
                    category.cover_image.save(f"{uuid4().hex}.{extension}", cover, save=False)
                    uploaded_image = category.cover_image.name

                category.save()
                if previous_image and previous_image != category.cover_image.name:
                    transaction.on_commit(partial(default_storage.delete, previous_image), robust=True)
        except Exception:
            if uploaded_image:
                default_storage.delete(uploaded_image)
            category.cover_image = previous_image
            raise


class ProductListView(LoginRequiredMixin, View):
    http_method_names = ["get", "head"]

    def get(self, request):
        require_staff(request.user)
        filters = ProductFilters(request.GET)
        products = Product.objects.order_by("-pk")
        if filters.is_valid():
            products = self.filter_products(products, filters.cleaned_data)
        page = Paginator(products, 20).get_page(request.GET.get("page"))
        return render(request, "dashboard/products.html", {"page": page, "filters": filters})

    def filter_products(self, products, data):
        query = data["q"]
        if query:
            fields = ("title", "product_code", "category__name")
            products = products.filter(pk__in=search_fields(products, query, fields))
        if data["status"]:
            products = products.filter(status=data["status"])
        return products


class ProductEditView(LoginRequiredMixin, View):
    http_method_names = ["get", "post"]

    def get(self, request, pk=None):
        require_staff(request.user)
        if pk is None and not Category.objects.exists():
            return self.redirect_to_category_add(request)
        product = get_object_or_404(Product, pk=pk) if pk is not None else None
        return self.show_form(request, ProductForm(instance=product), product)

    def post(self, request, pk=None):
        require_staff(request.user)
        if pk is None and not Category.objects.exists():
            return self.redirect_to_category_add(request)
        product = get_object_or_404(Product, pk=pk) if pk is not None else None
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            try:
                self.save_product(form)
            except ValidationError as error:
                form.add_error("swatches", error)
            except IntegrityError:
                form.add_error(None, "The code is already in use or the category changed. Review the form.")
            except OSError:
                form.add_error("swatches", "Could not save the swatches. Try again.")
            else:
                messages.success(request, "Fabric saved.")
                return redirect("dashboard:products")
        return self.show_form(request, form, product)

    def redirect_to_category_add(self, request):
        messages.info(request, "Create a category before adding a fabric.")
        return redirect("dashboard:category_add")

    def show_form(self, request, form, product):
        return render(request, "dashboard/catalog_form.html", {
            "form": form,
            "title": "Edit fabric" if product else "Add fabric",
            "product": product,
            "swatches": list(product.images.all()) if product else [],
            "back_url": "dashboard:products",
        })

    def save_product(self, form):
        product = form.save(commit=False)
        swatches = form.cleaned_data["swatches"]
        uploaded_files = []
        try:
            with transaction.atomic():
                existing_count = product.images.count() if product.pk else 0
                if existing_count + len(swatches) > MAX_IMAGES:
                    raise ValidationError(f"A fabric can have up to {MAX_IMAGES} swatches.")
                product.save()
                for swatch in swatches:
                    image = ProductImage(product=product)
                    extension = IMAGE_EXTENSIONS[swatch.image.format]
                    image.file.save(f"{uuid4().hex}.{extension}", swatch, save=False)
                    uploaded_files.append(image.file.name)
                    image.save()
        except Exception:
            # A database rollback leaves uploaded files on disk.
            for name in uploaded_files:
                default_storage.delete(name)
            raise


class RemoveImageView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk, image_pk):
        require_staff(request.user)
        with transaction.atomic():
            image = get_object_or_404(ProductImage, pk=image_pk, product_id=pk)
            image.delete()

            # Remove the file after the database confirms the deletion.
            transaction.on_commit(partial(image.file.delete, save=False), robust=True)

        messages.success(request, "Swatch removed.")
        return redirect("dashboard:product_edit", pk=pk)
