from django.shortcuts import render
from django.views import View
from django.views.generic import DetailView

from config.search import search_fields
from orders.forms import QuantityForm

from .models import Category, ProductImage, published_products


class StorefrontView(View):
    http_method_names = ["get", "head"]

    def get(self, request):
        query = request.GET.get("q", "").strip()[:100]
        products = self.find_products(query)
        categories = {category.pk: category for category in Category.objects.filter(is_active=True)}
        first_images = {}
        for image in ProductImage.objects.filter(product_id__in=[product.pk for product in products]):
            first_images.setdefault(image.product_id, image)

        products_by_category = {}
        for product in products:
            product.card_image = first_images.get(product.pk)
            category = categories.get(product.category_id)
            if category is not None:
                products_by_category.setdefault(category, []).append(product)

        if query:
            groups = list(products_by_category.items())
        else:
            for category in categories.values():
                if category.cover_image:
                    products_by_category.setdefault(category, [])
            groups = sorted(products_by_category.items(), key=lambda group: group[0].name)
        return render(request, "catalog/index.html", {"groups": groups, "query": query})

    def find_products(self, query):
        products = published_products().order_by("category__name", "category_id", "title", "pk")
        fields = ("title", "product_code", "composition", "category__name")
        for term in query.split():
            matching_ids = search_fields(products, term, fields)
            products = products.filter(pk__in=matching_ids)

        if query:
            search_code = query.lower()
            return sorted(products, key=lambda product: product.product_code.lower() != search_code)
        return list(products)


class ProductDetailView(DetailView):
    http_method_names = ["get", "head"]
    template_name = "catalog/product.html"
    context_object_name = "product"

    def get_queryset(self):
        return published_products()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["quantity_form"] = QuantityForm()
        return context
