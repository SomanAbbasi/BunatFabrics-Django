from decimal import Decimal
from uuid import uuid4

from django.utils.crypto import salted_hmac

from catalog.models import published_products

MAX_QUANTITY = 1_000_000
CART_KEY = "cart"
CHECKOUT_KEY = "checkout_key"


def read_cart(session):
    return session.get(CART_KEY, {}).copy()


def save_cart(session, cart):
    session[CART_KEY] = cart
    session[CHECKOUT_KEY] = str(uuid4())


def checkout_key(session):
    if CHECKOUT_KEY not in session:
        session[CHECKOUT_KEY] = str(uuid4())
    return session[CHECKOUT_KEY]


def clear_cart(session):
    session.pop(CART_KEY, None)
    session.pop(CHECKOUT_KEY, None)


def cart_lines(session, remove_unavailable=False):
    cart = read_cart(session)
    available_products = published_products().filter(pk__in=cart)
    products = {product.pk: product for product in available_products}
    lines = []
    for product_id, quantity in cart.items():
        product = products.get(int(product_id))
        if product is not None:
            lines.append({
                "product": product,
                "quantity": quantity,
                "total": product.price_pkr * quantity,
            })

    if remove_unavailable and len(lines) != len(cart):
        remaining = {str(line["product"].pk): line["quantity"] for line in lines}
        save_cart(session, remaining)
    return lines


def subtotal(lines):
    return sum((line["total"] for line in lines), Decimal("0.00"))


def quote_for(lines):
    # Ask the customer to review checkout again if the fabric or price changes.
    details = []
    for line in lines:
        product = line["product"]
        quantity = line["quantity"]
        details.append(
            f"{product.pk}:{product.product_code}:{product.title}:{product.price_pkr}:{product.unit}:{quantity}"
        )
    return salted_hmac("orders.checkout-quote", "|".join(details), algorithm="sha256").hexdigest()
