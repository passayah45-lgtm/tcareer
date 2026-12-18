"""Offline policy exercise only. No routes, grants, credentials, or persistent bindings."""
from dataclasses import dataclass
from uuid import UUID

from django.db.models import Count, Q

from apps.users.models import User, UserRole
from common.core_security import held


# Purpose is fixed by the private binding, never by a request parameter.
PURPOSES = {
    UserRole.SUPER_ADMIN: ("custody", "security_review"),
    UserRole.PLATFORM_ADMIN: ("operations", "aggregate_counts"),
    UserRole.INSTRUCTOR: ("teaching", "own_draft"),
    UserRole.STUDENT: ("learner_test", "own_sandbox"),
    UserRole.RECRUITER: ("organisation_test", "own_sandbox"),
}


@dataclass(frozen=True)
class Binding:
    account: UUID
    controller: UUID
    role: str


@dataclass(frozen=True)
class Review:
    actor: UUID
    controller: UUID
    purpose: str
    action: str
    subject: UUID | None
    restriction: str


class FounderAccounts:
    """Additional vetoes only. Passing a restriction never authenticates or authorizes."""

    def __init__(self, controller, accounts):
        if not isinstance(controller, UUID) or not controller.int:
            raise ValueError("Invalid controller")
        accounts = tuple(accounts)
        for attr in ("pk", "role", "email", "username"):
            fields = [getattr(a, attr) for a in accounts]
            if any(not v or not str(v).strip() for v in fields) or len({
                str(v).strip().casefold() for v in fields
            }) != len(PURPOSES):
                raise ValueError("Missing or duplicate account attribute")
        if len(accounts) != len(PURPOSES) or {a.role for a in accounts} != set(PURPOSES):
            raise ValueError("Unexpected role set")
        self._bindings = {a.pk: Binding(a.pk, controller, a.role) for a in accounts}

    def review(self, actor, action, *, subject=None, sandbox=False, assured=False):
        # In this exercise both identities are resolved from synthetic database rows.
        binding = self._bindings.get(actor.pk)
        if binding is None:
            raise ValueError("Unknown account")
        purpose, permitted = PURPOSES[binding.role]
        target = self._bindings.get(subject.pk) if subject is not None else None
        if not User.objects.filter(pk=binding.account, role=binding.role, is_active=True,
                                   is_email_verified=True).exists():
            reason = "binding_invalid"
        elif action == "independent_review":
            reason = ("same_controller" if target and target.controller == binding.controller
                      else "no_review_authority")
        elif action != permitted:
            reason = "outside_scope"
        elif purpose.endswith("_test") and not sandbox:
            reason = "sandbox_required"
        elif purpose in {"custody", "operations"} and held():
            reason = "privilege_hold"
        elif not assured:
            reason = "fresh_assurance_required"
        elif purpose not in {"custody", "operations"} and (
            subject is None or subject.pk != actor.pk
        ):
            reason = "wrong_owner"
        else:
            reason = "existing_permissions_still_required"
        return Review(actor.pk, binding.controller, purpose, action,
                      subject.pk if subject is not None else None, reason)

    def customer_accounts(self, rows):
        # Never count dormant internal accounts as acquired customers, even after revocation.
        return rows.exclude(pk__in=self._bindings)

    def registration_candidates(self, rows):
        return self.customer_accounts(rows).filter(
            role__in=[UserRole.STUDENT, UserRole.INSTRUCTOR, UserRole.RECRUITER]
        )

    def business_counts(self, users, organisations):
        counts = self.customer_accounts(users).aggregate(
            learners=Count("pk", filter=Q(role=UserRole.STUDENT, is_active=True)),
            instructors=Count("pk", filter=Q(role=UserRole.INSTRUCTOR, is_active=True)),
            recruiters=Count("pk", filter=Q(role=UserRole.RECRUITER, is_active=True)),
        )
        counts["organisations"] = organisations.exclude(owner_id__in=self._bindings).count()
        return counts
