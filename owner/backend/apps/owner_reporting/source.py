"""Consume only the minimal transactional feed, never the main user table."""
from django.db import connections, transaction
from django.utils import timezone

from . import delivery, service
from .proofs import require


def import_committed(limit=40):
    require(type(limit) is int and 1 <= limit <= 40 and not transaction.get_connection().in_atomic_block)
    approval = service._event_policy()
    require(type(approval) is delivery.DeliveryApproval)
    # A crash between stores leaves the source unacknowledged. The stable event
    # digest makes the next import a no-op, not a second notification.
    source = connections["registration_source"]
    with transaction.atomic(using="registration_source"), source.cursor() as cursor:
        cursor.execute("""
            SELECT event, occurred, role FROM notifications_ownerregistrationevent
            WHERE policy = %s AND NOT consumed
            ORDER BY occurred, event LIMIT %s FOR UPDATE SKIP LOCKED
        """, [approval.pin, limit])
        events = cursor.fetchall()
        for digest, occurred, role in events:
            require(service._event_policy() == approval and timezone.is_aware(occurred))
            service.record_registration(digest, occurred, role, controlled=False)
            cursor.execute("""
                UPDATE notifications_ownerregistrationevent SET consumed = TRUE
                WHERE event = %s AND policy = %s AND NOT consumed
            """, [digest, approval.pin])
            require(cursor.rowcount == 1)
    return len(events)
