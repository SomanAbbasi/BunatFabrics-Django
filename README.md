# Bunat Fabrics

A small Django shop for wholesale fabrics. Customers browse fabrics, place orders, and track delivery. Staff manage the catalog and orders.

## Run locally

Use Python 3.10 or newer. In the project folder, run these commands.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## Add a fabric

1. Open [the staff dashboard](http://127.0.0.1:8000/admin/) and sign in with the account from `createsuperuser`.
2. Go to **Categories → Add category**. Give the category a name and a slug such as `cotton`. Keep **Visible** checked.
3. Go to **Fabrics → Add fabric**. Pick the category, enter a unique code such as `COTTON-01`, fill in the fabric details, and optionally upload swatches. Choose **Published**, then save.
4. Open [the storefront](http://127.0.0.1:8000/) to see the fabric. Categories and products start empty on a fresh database.

To try checkout, sign out of the staff account and create a customer account. Bank transfer and cash on delivery are recorded on the order. Password reset and email confirmation links appear in the local server terminal.

## How the code is organized

| Folder | What it does |
| --- | --- |
| `config/` | Project settings and main URL routes |
| `accounts/` | Sign-in, profiles, and passwords |
| `catalog/` | Fabric and category models, public catalog, and staff catalog forms |
| `orders/` | Cart, checkout, order history, and fulfillment rules |
| `dashboard/` | Staff overview and order pages |
| `templates/` | HTML pages and shared parts |
| `static/` | CSS, icons, and design images |

Start with `urls.py` to find a page, then follow it to the view function. Django models and forms use classes to declare database fields and validation rules. The view functions handle requests and choose what page to render.

### Follow a request

- **Add a fabric.** `catalog/staff_views.py` receives the staff form. `catalog/forms.py` checks the input. The view saves the fabric to SQLite and uploads swatches to `media/swatches/`. `catalog/views.py` displays published fabrics from visible categories.
- **Place an order.** `orders/cart.py` tracks products and quantities in the browser session. `orders/views.py` handles the checkout form, and `orders/checkout.py` saves the order and its items together.
- **Manage an account.** `accounts/views.py` handles sign-in and profile edits. `accounts/security_views.py` contains the password pages and email confirmation.

## Checks

The tests create their own sample records in a temporary database.

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```
