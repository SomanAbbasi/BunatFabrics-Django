from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from orders.forms import QuantityForm

from .models import Category, published_products


@require_safe
def storefront(request):
    query = request.GET.get("q", "").strip()[:100]
    products = published_products().select_related("category").prefetch_related("images")
    for term in query.split():
        products = products.filter(
            Q(title__icontains=term)
            | Q(product_code__icontains=term)
            | Q(composition__icontains=term)
            | Q(category__name__icontains=term)
        )

    products = products.order_by("category__name", "category_id", "title", "pk")
    if query:
        # Put an exact code match first and keep the other results in their usual order.
        search_code = query.lower()
        products = sorted(products, key=lambda product: product.product_code.lower() != search_code)

    products_by_category = {}
    for product in products:
        products_by_category.setdefault(product.category, []).append(product)

    if not query:
        for category in Category.objects.filter(is_active=True).exclude(cover_image=""):
            products_by_category.setdefault(category, [])
        groups = sorted(products_by_category.items(), key=lambda group: group[0].name)
    else:
        groups = list(products_by_category.items())
    return render(request, "catalog/index.html", {"groups": groups, "query": query})


@require_safe
def product_detail(request, pk):
    product = get_object_or_404(published_products().select_related("category").prefetch_related("images"), pk=pk)
    return render(request, "catalog/product.html", {"product": product, "quantity_form": QuantityForm()})
