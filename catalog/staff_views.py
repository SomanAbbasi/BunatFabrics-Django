from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from accounts.permissions import require_staff

from .forms import IMAGE_EXTENSIONS, MAX_IMAGES, CategoryForm, ProductFilters, ProductForm
from .models import Category, Product, ProductImage


@login_required
@require_safe
def category_list(request):
    require_staff(request.user)
    categories = Category.objects.annotate(product_count=Count("products")).order_by("name", "pk")
    page = Paginator(categories, 20).get_page(request.GET.get("page"))
    return render(request, "dashboard/categories.html", {"page": page})


@login_required
@require_http_methods(["GET", "POST"])
def category_edit(request, pk=None):
    require_staff(request.user)
    category = get_object_or_404(Category, pk=pk) if pk is not None else None
    cover_url = category.cover_image.url if category and category.cover_image else ""
    if request.method == "POST":
        form = CategoryForm(request.POST, request.FILES, instance=category)
    else:
        form = CategoryForm(instance=category)
    if form.is_valid():
        try:
            save_category(form)
        except IntegrityError:
            form.add_error(None, "That category name or slug is already in use.")
        except OSError:
            form.add_error("cover_image", "Could not save the cover image. Try again.")
        else:
            messages.success(request, "Category saved.")
            return redirect("dashboard:categories")

    return render(request, "dashboard/catalog_form.html", {
        "form": form, "cover_url": cover_url, "title": "Edit category" if category else "Add category",
        "back_url": "dashboard:categories",
    })


@login_required
@require_safe
def product_list(request):
    require_staff(request.user)
    filters = ProductFilters(request.GET)
    products = Product.objects.select_related("category").prefetch_related("images").order_by("-pk")
    if filters.is_valid():
        query = filters.cleaned_data["q"]
        status = filters.cleaned_data["status"]
        if query:
            products = products.filter(
                Q(title__icontains=query) | Q(product_code__icontains=query)
                | Q(category__name__icontains=query)
            )
        if status:
            products = products.filter(status=status)
    page = Paginator(products, 20).get_page(request.GET.get("page"))
    return render(request, "dashboard/products.html", {"page": page, "filters": filters})


@login_required
@require_http_methods(["GET", "POST"])
def product_edit(request, pk=None):
    require_staff(request.user)
    if pk is None and not Category.objects.exists():
        messages.info(request, "Create a category before adding a fabric.")
        return redirect("dashboard:category_add")

    product = get_object_or_404(Product, pk=pk) if pk is not None else None
    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES, instance=product)
    else:
        form = ProductForm(instance=product)
    if form.is_valid():
        try:
            save_product(form)
        except ValidationError as error:
            form.add_error("swatches", error)
        except IntegrityError:
            form.add_error(None, "The code is already in use or the category changed. Review the form.")
        except OSError:
            form.add_error("swatches", "Could not save the swatches. Try again.")
        else:
            messages.success(request, "Fabric saved.")
            return redirect("dashboard:products")

    return render(request, "dashboard/catalog_form.html", {
        "form": form, "product": product, "swatches": list(product.images.all()) if product else [],
        "title": "Edit fabric" if product else "Add fabric",
        "back_url": "dashboard:products",
    })


@login_required
@require_POST
def remove_image(request, pk, image_pk):
    require_staff(request.user)
    with transaction.atomic():
        image = get_object_or_404(ProductImage, pk=image_pk, product_id=pk)
        image.delete()

        def delete_uploaded_file():
            image.file.delete(save=False)

        # Remove the file after the database confirms the deletion.
        transaction.on_commit(delete_uploaded_file, robust=True)
    messages.success(request, "Swatch removed.")
    return redirect("dashboard:product_edit", pk=pk)


def save_category(form):
    category = form.save(commit=False)
    previous_image = ""
    uploaded_image = ""
    try:
        with transaction.atomic():
            if category.pk:
                previous_image = get_object_or_404(Category, pk=category.pk).cover_image.name
            if "cover_image" not in form.changed_data:
                category.cover_image = previous_image
            else:
                cover = form.cleaned_data["cover_image"]
                if cover:
                    extension = IMAGE_EXTENSIONS[cover.image.format]
                    category.cover_image.save(f"{uuid4().hex}.{extension}", cover, save=False)
                    uploaded_image = category.cover_image.name
            category.save()
            if previous_image and previous_image != category.cover_image.name:
                transaction.on_commit(lambda: default_storage.delete(previous_image), robust=True)
    except Exception:
        if uploaded_image:
            default_storage.delete(uploaded_image)
        category.cover_image = previous_image
        raise


def save_product(form):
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
                filename = f"{uuid4().hex}.{extension}"
                image.file.save(filename, swatch, save=False)
                uploaded_files.append(image.file.name)
                image.save()
    except Exception:
        # A database rollback leaves uploaded files on disk.
        for name in uploaded_files:
            default_storage.delete(name)
        raise
