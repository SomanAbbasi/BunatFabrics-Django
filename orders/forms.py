import re

from django import forms
from django.core.validators import MinLengthValidator

from .cart import MAX_QUANTITY
from .models import Order


class QuantityForm(forms.Form):
    quantity = forms.IntegerField(min_value=1, max_value=MAX_QUANTITY, initial=1)


class CheckoutForm(forms.Form):
    phone = forms.CharField(max_length=21, widget=forms.TextInput(attrs={"autocomplete": "tel", "type": "tel"}))
    address = forms.CharField(
        max_length=500, validators=[MinLengthValidator(10)],
        widget=forms.Textarea(attrs={"autocomplete": "street-address", "rows": 3}),
    )
    city = forms.CharField(max_length=80, widget=forms.TextInput(attrs={"autocomplete": "address-level2"}))
    payment_method = forms.ChoiceField(choices=[("", "Choose payment method"), *Order.Payment.choices])
    checkout_key = forms.UUIDField(widget=forms.HiddenInput)
    quote = forms.CharField(max_length=64, widget=forms.HiddenInput)

    def clean_phone(self):
        phone = self.cleaned_data["phone"]
        digits = re.sub(r"[^0-9]", "", phone)
        if not re.fullmatch(r"\+?[0-9][0-9 ().-]{6,19}", phone) or not 7 <= len(digits) <= 15:
            raise forms.ValidationError("Enter a valid phone number.")
        return phone
