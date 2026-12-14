from django import forms
from django.core.files.uploadedfile import UploadedFile

from .models import Category, Product

MAX_IMAGES = 6
MAX_IMAGE_BYTES = 2_000_000
IMAGE_EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
IMAGE_TYPES = "image/jpeg,image/png,image/webp"


def validate_image(image):
    if image.size > MAX_IMAGE_BYTES:
        raise forms.ValidationError("Images must be 2 MB or smaller.")
    if image.image.format not in IMAGE_EXTENSIONS:
        raise forms.ValidationError("Use a JPEG, PNG, or WebP image.")


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "slug", "description", "cover_image", "is_active")
        widgets = {"cover_image": forms.ClearableFileInput(attrs={"accept": IMAGE_TYPES})}
        help_texts = {"cover_image": "JPEG, PNG, or WebP, up to 2 MB."}

    def clean_slug(self):
        return self.cleaned_data["slug"].lower()

    def clean_cover_image(self):
        cover = self.cleaned_data["cover_image"]
        if isinstance(cover, UploadedFile):
            validate_image(cover)
        return cover


class SwatchInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class ProductForm(forms.ModelForm):
    swatches = forms.Field(
        required=False,
        widget=SwatchInput(attrs={"accept": IMAGE_TYPES}),
        help_text="Up to six JPEG, PNG, or WebP images, 2 MB each.",
    )

    class Meta:
        model = Product
        fields = (
            "category", "product_code", "title", "description", "composition",
            "width_inch", "weight_gsm", "unit", "price_pkr", "status",
        )

    def clean_product_code(self):
        return self.cleaned_data["product_code"].upper()

    def clean_swatches(self):
        uploads = self.cleaned_data["swatches"] or []
        if len(uploads) > MAX_IMAGES:
            raise forms.ValidationError(f"Upload up to {MAX_IMAGES} swatches.")

        image_field = forms.ImageField()
        images = []
        for upload in uploads:
            image = image_field.clean(upload)
            validate_image(image)
            images.append(image)
        return images


class ProductFilters(forms.Form):
    q = forms.CharField(
        label="Search fabrics", max_length=150, required=False,
        widget=forms.TextInput(attrs={"placeholder": "Fabric name, code or category"}),
    )
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + Product.Status.choices)
