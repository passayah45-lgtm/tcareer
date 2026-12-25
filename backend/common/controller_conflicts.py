"""Deny-only extension of the account checks, never proof of independent identity."""
import json
from uuid import UUID

from django.conf import settings
from django.db.models import Q


def controlled_accounts():
    """Validate the same private role map for metrics, registration mail and reviews."""
    from apps.users.models import User

    raw = settings.FOUNDER_CONTROLLED_ACCOUNTS
    if not isinstance(raw, str) or not raw.lstrip().startswith("{") or len(raw) > 512:
        return None
    try:
        pairs = json.loads(raw, object_pairs_hook=list)
        roles = dict(pairs)
        required = {"super_admin", "platform_admin", "instructor"}
        if set(roles) not in (required, required | {"student", "recruiter"}) or len(pairs) != len(roles):
            return None
        ids = {UUID(value): role for role, value in roles.items() if isinstance(value, str)}
    except (TypeError, ValueError):
        return None
    if len(ids) != len(roles):
        return None
    # An exclusions-only roster needs no mailbox. A partially configured
    # destination or another controlled login is not a founder binding.
    recipient = settings.FOUNDER_ALERT_USER_ID
    address = settings.FOUNDER_ALERT_EMAIL
    roster = User.objects.filter(pk__in=ids)
    if recipient or address:
        if not isinstance(address, str) or not address.strip() or not isinstance(recipient, str):
            return None
        if not any(role == "super_admin" and str(pk) == recipient for pk, role in ids.items()):
            return None
        roster = roster.filter(~Q(role="super_admin") | Q(email__iexact=address.strip(), is_email_verified=True))
    if dict(roster.values_list("pk", "role")) != ids:
        return None
    return frozenset(ids)


def excluded_reviewers(actor_id):
    """Return accounts which cannot be the actor's independent counterparty.

    None means the configured ownership map cannot be trusted. Installations
    without founder configuration retain the existing same-account boundary.
    """
    if not actor_id:
        return None
    if not (settings.FOUNDER_CONTROLLED_ACCOUNTS or settings.FOUNDER_ALERT_USER_ID or settings.FOUNDER_ALERT_EMAIL):
        return frozenset([actor_id])
    controlled = controlled_accounts()
    if controlled is None:
        return None
    return controlled if actor_id in controlled else frozenset([actor_id])


def review_conflict(actor_id, *other_ids):
    excluded = excluded_reviewers(actor_id)
    return excluded is None or not excluded.isdisjoint(other_ids)
