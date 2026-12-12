from django import forms

from catalog.models import Category, Product
from orders.models import Order

MAX_IMAGES = 6
MAX_SWATCH_BYTES = 2_000_000
IMAGE_EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "slug", "description", "is_active")

    def clean_slug(self):
        return self.cleaned_data["slug"].lower()


class SwatchInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class SwatchField(forms.ImageField):
    widget = SwatchInput(attrs={"accept": "image/jpeg,image/png,image/webp"})

    def clean(self, data, initial=None):
        files = data or []
        if len(files) > MAX_IMAGES:
            raise forms.ValidationError(f"Upload up to {MAX_IMAGES} swatches.")
        images = []
        for file in files:
            if file.size > MAX_SWATCH_BYTES:
                raise forms.ValidationError("Swatches must be 2 MB or smaller.")
            image = super().clean(file, initial)
            if image.image.format not in IMAGE_EXTENSIONS:
                raise forms.ValidationError("Use JPEG, PNG, or WebP swatches.")
            images.append(image)
        return images


class ProductForm(forms.ModelForm):
    swatches = SwatchField(required=False, help_text="Up to six JPEG, PNG, or WebP images, 2 MB each.")

    class Meta:
        model = Product
        fields = (
            "category", "product_code", "title", "description", "composition",
            "width_inch", "weight_gsm", "unit", "price_pkr", "status",
        )

    def clean_product_code(self):
        return self.cleaned_data["product_code"].upper()


class OrderFilters(forms.Form):
    q = forms.CharField(
        label="Search orders", max_length=150, required=False,
        widget=forms.TextInput(attrs={"placeholder": "Order number, name or email"}),
    )
    status = forms.ChoiceField(required=False, choices=[("", "All statuses"), *Order.Status.choices])
    date = forms.DateField(required=False, input_formats=["%Y-%m-%d"], widget=forms.DateInput(attrs={"type": "date"}))


class ProductFilters(forms.Form):
    q = forms.CharField(
        label="Search fabrics", max_length=150, required=False,
        widget=forms.TextInput(attrs={"placeholder": "Fabric name, code or category"}),
    )
    status = forms.ChoiceField(required=False, choices=[("", "All statuses"), *Product.Status.choices])


class StatusForm(forms.Form):
    expected = forms.ChoiceField(choices=Order.Status, widget=forms.HiddenInput)
    status = forms.ChoiceField(label="Next status")
    tracking_number = forms.CharField(label="Tracking or bilty number", max_length=120, required=False)
    dispatch_notes = forms.CharField(
        max_length=1000, required=False, help_text="Visible to the customer.",
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, status_choices, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [("", "Choose a status"), *status_choices]
