from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from orders.forms import QuantityForm

from .models import published_products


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
    products_by_category = {}
    search_code = query.lower()
    exact_category = None
    for product in products:
        category_products = products_by_category.setdefault(product.category, [])
        if product.product_code.lower() == search_code:
            category_products.insert(0, product)
            exact_category = product.category
        else:
            category_products.append(product)

    # An exact code match puts its category first.
    groups = []
    if exact_category is not None:
        groups.append((exact_category, products_by_category.pop(exact_category)))
    groups.extend(products_by_category.items())
    return render(request, "catalog/index.html", {"groups": groups, "query": query})


@require_safe
def product_detail(request, pk):
    product = get_object_or_404(published_products().select_related("category").prefetch_related("images"), pk=pk)
    return render(request, "catalog/product.html", {"product": product, "quantity_form": QuantityForm()})
