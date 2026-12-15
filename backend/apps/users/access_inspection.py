"""Root-only explanation of current sources. Never used to authorize an operation."""
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.certificates.standards import grants
from apps.organizations.models import Organization
from apps.profiles.language_access import mandates, scopes
from common.permission_service import PermissionService as Policy
from . import governance
from .internal_access import internal_reviewer
from .models import User
from .staff_access import highest, protected_accounts, verified
from .staff_catalog import TITLES
from .staff_models import StaffAppointment


def _framework_sources(user):
    # Inspect real rows rather than a cached has_perm result or a superuser wildcard.
    sources = {}
    for app, code in user.user_permissions.values_list("content_type__app_label", "codename"):
        sources[f"{app}.{code}"] = ["direct"]
    for group, app, code in user.groups.values_list(
        "pk", "permissions__content_type__app_label", "permissions__codename"
    ):
        if code:
            sources.setdefault(f"{app}.{code}", []).append(f"group:{group}")
    return sources


def _appointment(row, manager_ids, proof):
    from .lifecycle import delegated_roles
    shown = governance.describe(row)
    title = TITLES[row.role]
    blockers = []
    if shown["state"] != "active":
        blockers.append(shown["state"])
    if not row.holder.is_active:
        blockers.append("inactive_account")
    if row.department.archived:
        blockers.append("archived_department")
    if title.status != "operational":
        blockers.append(title.status)
    if row.source == "appointment" and not proof:
        blockers.append("email_or_attestation_missing")
    if row.holder.role == "internal" and (not row.accepted_at or row.source != "appointment"):
        blockers.append("not_accepted")
    if row.source == "legacy" and not (row.holder.is_staff and any(
        Policy.explicitly_granted(row.holder, code) for code in title.capabilities
    )):
        blockers.append("legacy_grant_missing")
    return {
        "id": row.pk, "role": row.role, "department": row.department_id,
        "pathway": row.pathway, "source": row.source, "state": shown["state"],
        "needs_review": shown["needs_review"], "restrictions": blockers,
        "effective": [] if blockers else shown["effective_permissions"],
        "delegated_editor_roles": delegated_roles(row) if row.pk in manager_ids else [],
    }


def _organization(user, organization):
    org = get_object_or_404(Organization, pk=organization)
    active = user.is_active and user.role != "internal"
    decisions = {
        "manage": active and Policy.can_manage_organization(user, org),
        "reports": active and Policy.can_view_enterprise_reports(user, org),
        "audit_export": active and Policy.can_create_enterprise_export(user, org, "audit_logs"),
    }
    assignments = []
    for membership in user.organization_memberships.filter(organization=org).order_by("pk"):
        item = {"membership": membership.pk, "role": membership.role, "status": membership.status,
                "assignments": []}
        for kind, relation, check in (
            ("department", "department_memberships", Policy.can_manage_department),
            ("team", "team_memberships", Policy.can_manage_team),
            ("cohort", "cohort_memberships", Policy.can_manage_cohort),
        ):
            links = getattr(membership, relation).filter(**{kind + "__organization": org}).select_related(kind)
            for link in links:
                target = getattr(link, kind)
                item["assignments"].append({"kind": kind, "target": target.pk, "role": link.role,
                                            "account_can_manage": active and check(user, target)})
        assignments.append(item)
    return {"id": org.pk, "status": org.status, "memberships": assignments,
            "current_service_checks": decisions}


@transaction.atomic
def explain(actor, account, organization=None):
    if not highest(actor) or actor.role == "internal":
        raise PermissionDenied()
    user = get_object_or_404(User, pk=account)
    proof = verified(user)
    managers = set(governance.managers(user).values_list("pk", flat=True))
    rows = StaffAppointment.objects.filter(holder=user).select_related("department", "holder", "issuer")
    external = user.is_active and user.role != "internal"
    result = {
        "account": user.pk, "classification": user.role, "active": user.is_active,
        "django_admin_protected_target": protected_accounts().filter(pk=user.pk).exists(),
        "platform_root_target": user.is_superuser, "django_staff": user.is_staff,
        "current_staff_proof": proof,
        "framework_sources_not_entitlements": _framework_sources(user),
        "appointments": [_appointment(row, managers, proof) for row in rows.order_by("pk")],
        "current_checks": {
            "highest": external and highest(user),
            "platform_administration": external and Policy.is_platform_admin(user),
            "staff_management": (external and highest(user)) or bool(managers),
            "learner_participation": external and Policy.can_participate_as_learner(user),
            "lms_review": user.is_active and (internal_reviewer(user) if user.role == "internal"
                                               else Policy.is_academic_reviewer(user)),
            "global_verification": external and Policy.can_manage_verification(user),
            "editorial": {action: sorted(paths) for action, paths in Policy.editorial_scopes(user).items()},
            "certification": grants(user),
        },
        "language_mandates": list(mandates(user).values("appointment_id", "programme__language_id")),
        "limits": "Current prerequisites only. Target, workflow, session and separation checks still apply.",
    }
    if organization is not None:
        result["organization"] = _organization(user, organization)
    governance.audit(actor, user, "access_inspected", organization_scope=str(organization or ""))
    return result
