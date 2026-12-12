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
    previous = data["expected"]
    status = data["status"]
    if status not in TRANSITIONS.get(previous, ()):
        return False

    with transaction.atomic():
        updated = Order.objects.filter(pk=order_id, status=previous).update(
            status=status,
            tracking_number=data["tracking_number"],
            dispatch_notes=data["dispatch_notes"],
        )
        if not updated:
            return False
        StatusChange.objects.create(
            order_id=order_id, old_status=previous, new_status=status,
            changed_by=staff, staff_name=staff.get_full_name() or staff.email,
        )
    return True
