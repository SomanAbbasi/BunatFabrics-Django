# Bunat Fabrics

A Django wholesale fabric store. Customers can browse swatches, place orders, and track delivery. Staff manage fabrics, categories, and order fulfillment from a compact dashboard.

## Run locally

Use Python 3.10 or newer. From this folder, run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_catalog
python manage.py createsuperuser
python manage.py runserver
```

- Open [the storefront](http://127.0.0.1:8000/) to browse the starter fabrics. Create a customer account from the sign-in page to try checkout.
- Open [the staff dashboard](http://127.0.0.1:8000/admin/) and sign in with the superuser you created. Add fabrics and categories, or open an order to update its status and tracking details.
- For password resets or email changes, copy the confirmation link from the runserver terminal. Local email is printed there.
- The starter catalog includes estimated PKR prices. You can run `seed_catalog` again to add missing starter products while keeping edits to existing entries.

Checkout records bank transfer or cash on delivery as the customer's payment method. Use a fresh SQLite database for this version. Existing PHP accounts and orders require a separate migration.

## Where things live

| Folder | What it contains |
| --- | --- |
| `accounts/` | Sign-up, sign-in, password reset, and account settings |
| `catalog/` | Categories, fabrics, swatches, and storefront search |
| `orders/` | Session cart, checkout, order history, and fulfillment rules |
| `dashboard/` | Staff views and forms |
| `templates/` | The HTML for each area |
| `static/css/site.css` | Shared storefront and dashboard styles |
| `config/` | Project settings and main URL configuration |

Each feature's `urls.py` points to functions in its `views.py`. Form validation lives in `forms.py` and database models live in `models.py`.

## Checks

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```
