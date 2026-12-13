from django.db import transaction

from .models import Order, StatusChange

Status = Order.Status

TRANSITIONS = {
    Status.PENDING: (Status.CONFIRMED, Status.REJECTED),
    Status.CONFIRMED: (Status.PROCESSING, Status.CANCELLED),
    Status.PROCESSING: (Status.DISPATCHED,),
    Status.DISPATCHED: (Status.DELIVERED,),
}


def next_statuses(status):
    return [(choice, choice.label) for choice in TRANSITIONS.get(status, ())]


def change_status(order_id, staff, data):
    expected_status = data["expected"]
    new_status = data["status"]
    if new_status not in TRANSITIONS.get(expected_status, ()):
        return False

    with transaction.atomic():
        # Another staff member may have updated this order since the form opened.
        updated = Order.objects.filter(pk=order_id, status=expected_status).update(
            status=new_status,
            tracking_number=data["tracking_number"],
            dispatch_notes=data["dispatch_notes"],
        )
        if not updated:
            return False
        StatusChange.objects.create(
            order_id=order_id, old_status=expected_status, new_status=new_status,
            changed_by=staff, staff_name=staff.get_full_name() or staff.email,
        )
    return True
