"""Deny-only extension of the account checks, never proof of independent identity."""
from django.conf import settings


def excluded_reviewers(actor_id):
    """Return accounts which cannot be the actor's independent counterparty.

    None means the configured ownership map cannot be trusted. Installations
    without founder configuration retain the existing same-account boundary.
    """
    if not actor_id:
        return None
    if not settings.FOUNDER_CONTROLLED_ACCOUNTS and not settings.FOUNDER_ALERT_USER_ID:
        return frozenset([actor_id])
    from common.founder_operations import controlled_accounts

    controlled = controlled_accounts()
    if controlled is None:
        return None
    if settings.FOUNDER_ALERT_USER_ID and not any(
        str(pk) == settings.FOUNDER_ALERT_USER_ID for pk in controlled
    ):
        return None
    return controlled if actor_id in controlled else frozenset([actor_id])


def review_conflict(actor_id, *other_ids):
    excluded = excluded_reviewers(actor_id)
    return excluded is None or not excluded.isdisjoint(other_ids)
