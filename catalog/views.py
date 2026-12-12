from itertools import groupby

from django.db.models import Case, Q, Value, When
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
            Q(title__icontains=term) | Q(product_code__icontains=term)
            | Q(composition__icontains=term) | Q(category__name__icontains=term)
        )
    products = products.annotate(
        exact_code=Case(When(product_code__iexact=query, then=Value(0)), default=Value(1))
    ).order_by("category__name", "category_id", "exact_code", "title", "pk")
    groups = [
        (category, list(items)) for category, items in groupby(products, key=lambda product: product.category)
    ]
    groups.sort(key=lambda group: group[1][0].exact_code)
    return render(request, "catalog/index.html", {"groups": groups, "query": query})


@require_safe
def product_detail(request, pk):
    product = get_object_or_404(published_products().select_related("category").prefetch_related("images"), pk=pk)
    return render(request, "catalog/product.html", {"product": product, "quantity_form": QuantityForm()})
