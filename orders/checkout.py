from django.db import transaction
from django.utils.crypto import constant_time_compare

from .cart import CHECKOUT_KEY, cart_lines, quote_for
from .models import Order, OrderItem


def place_order(customer, session, details):
    with transaction.atomic():
        submitted_key = details["checkout_key"]
        # A repeated submission returns the existing order.
        existing_order = customer.orders.filter(checkout_key=submitted_key).first()
        if existing_order:
            return existing_order
        if str(submitted_key) != session.get(CHECKOUT_KEY):
            return None

        lines = cart_lines(session)
        if not lines or not constant_time_compare(details["quote"], quote_for(lines)):
            return None

        order = Order.objects.create(
            customer=customer,
            checkout_key=submitted_key,
            delivery_name=customer.get_full_name() or customer.email[:150],
            phone=details["phone"],
            address=details["address"],
            city=details["city"],
            payment_method=details["payment_method"],
        )

        # Keep receipt details even if staff later edit the fabric.
        for line in lines:
            product = line["product"]
            OrderItem.objects.create(
                order=order,
                product=product,
                product_code=product.product_code,
                title=product.title,
                unit=product.unit,
                unit_price_pkr=product.price_pkr,
                quantity=line["quantity"],
            )
        return order
