from dataclasses import dataclass
from decimal import Decimal
from uuid import uuid4

from django.utils.crypto import salted_hmac

from catalog.models import Product, published_products

MAX_QUANTITY = 1_000_000
CART_KEY = "cart"
CHECKOUT_KEY = "checkout_key"


@dataclass
class CartLine:
    product: Product
    quantity: int

    @property
    def total(self):
        return self.product.price_pkr * self.quantity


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


def cart_lines(session, *, prune=False):
    cart = read_cart(session)
    products = published_products().in_bulk(cart.keys())
    lines = [
        CartLine(products[int(pk)], quantity)
        for pk, quantity in cart.items()
        if int(pk) in products
    ]
    if prune and len(lines) != len(cart):
        save_cart(session, {str(line.product.pk): line.quantity for line in lines})
    return lines


def subtotal(lines):
    return sum((line.total for line in lines), Decimal("0.00"))


def quote_for(lines):
    prices = [
        f"{line.product.pk}:{line.product.price_pkr}:{line.product.unit}:{line.quantity}"
        for line in lines
    ]
    return salted_hmac("orders.checkout-quote", "|".join(prices), algorithm="sha256").hexdigest()
