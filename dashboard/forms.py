from django import forms

from orders.models import Order


class OrderFilters(forms.Form):
    q = forms.CharField(
        label="Search orders", max_length=150, required=False,
        widget=forms.TextInput(attrs={"placeholder": "Order number, name or email"}),
    )
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + Order.Status.choices)
    date = forms.DateField(required=False, input_formats=["%Y-%m-%d"], widget=forms.DateInput(attrs={"type": "date"}))


class StatusForm(forms.Form):
    expected = forms.ChoiceField(choices=Order.Status, widget=forms.HiddenInput)
    status = forms.ChoiceField(label="Next status")
    tracking_number = forms.CharField(label="Tracking or bilty number", max_length=120, required=False)
    dispatch_notes = forms.CharField(
        max_length=1000, required=False, help_text="Visible to the customer.",
        widget=forms.Textarea(attrs={"rows": 3}),
    )
