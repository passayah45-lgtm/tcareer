"""Offline evidence only. No runtime module reads this register."""
import ast
import csv
import inspect
import io
import re
from collections import Counter, defaultdict

from django.apps import apps
from django.contrib import admin
from django.contrib.auth import get_permission_codename

from apps.organizations.models import OrganizationRole
from apps.users.models import UserRole
from apps.users.staff_catalog import CAPABILITIES, TITLES
from common.candidate_visibility import CandidateVisibilityService
from common.entitlements import EntitlementService
from common.permission_service import PermissionService
from common.privacy import PrivacyService


# Documentation, never imported by the application. The effective decision
# remains in the referenced handler and the domain services it invokes.
CUSTOM = {
    "review_english_placement": "Independent placement reviewer; direct grant for activation",
    "participate_as_learner": "Student or current direct/group grant; not content entitlement",
    "approve_english_resource": "Editorial reviewer within pathway; check separate resource admin",
    "publish_academicitem": "Publisher within pathway, independent release rules",
    "manage_learning_languages": "Verified unrestricted publisher plus language configuration grant",
    "review_trial_cancellations": "Privileged investigation only; not ordinary lesson participation",
    "review_english_offer": "English reviewer or platform exception; not other languages",
    "moderate_teacher_rating": "Explicit review moderator and moderation constraints",
}
STAFF = {
    "workspace": "read only; single current appointment or existing executive pilot scope; no implied domain authority",
    "requests": "scoped queue and filters; decision rechecked independently; no requester or beneficiary approval",
    "leadership": "current leadership, assignment and review counts in authorized departments and pathways",
    "lifecycle": "existing appointment authority; delegation, reporting and departure require highest trust",
    "expiring": "visible appointments with a future end",
    "overview": "highest or scoped lead; counts over visible appointments and requests only",
    "catalog": "highest or scoped lead",
    "accounts": "highest or scoped lead by exact email",
    "appointments": "highest or scoped lead; delegation required to invite",
    "access": "highest or scoped lead; profile anchor and returned posts independently scoped",
    "explain": "highest only; mandatory audit",
    "audit": "highest or scoped lead for visible appointments",
    "directory": "highest or scoped lead",
    "restricted": "highest or scoped lead",
    "invitations": "highest or scoped lead",
    "departments": "highest only",
    "identities": "highest only; no self-attestation",
    "academic": "highest or scoped Academic Director",
}


def source_index(root):
    references = defaultdict(set)
    tasks, calls = [], defaultdict(set)
    for path in sorted((root / "backend").rglob("*.py")):
        if set(path.parts) & {"tests", "migrations", "__pycache__"} or path.name.startswith("test_"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                calls[node.attr].add(path.relative_to(root).as_posix())
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if re.fullmatch(r"(?:\w+\.)?\w+", node.value):
                    references[node.value].add(f"{path.relative_to(root).as_posix()}:{node.lineno}")
            if not isinstance(node, ast.FunctionDef):
                continue
            for decorator in node.decorator_list:
                func = decorator.func if isinstance(decorator, ast.Call) else decorator
                if ast.unparse(func).split(".")[-1] in ("task", "shared_task"):
                    tasks.append((path.relative_to(root).as_posix(), node.name, node.lineno))
    return references, tasks, calls


def inventory(root, routes, leads, locate, *, write):
    out = root / "docs" / "governance-permissions.tsv"
    entries = []
    refs, tasks, calls = source_index(root)
    for model in apps.get_models():
        meta = model._meta
        handler = admin.site._registry.get(model)
        declared = [(get_permission_codename(verb, meta), f"{verb} {meta.verbose_name}", "default")
                    for verb in meta.default_permissions]
        declared.extend((code, str(label), "custom") for code, label in meta.permissions)
        for code, label, kind in declared:
            key = f"{meta.app_label}.{code}"
            uses = sorted(p for p in refs[key] | refs[code]
                          if not p.split(":")[0].endswith("models.py"))
            where = ([locate(type(handler))] if handler else []) + uses
            if code.startswith("certify_"):
                where.append("backend/apps/certificates/standards.py:grants")
            eligible = CUSTOM.get(code, "framework grants; see domain exceptions")
            if code.startswith("certify_"):
                eligible = "Explicit operation, role, language and appointment version; local demo only"
            elif kind == "custom" and meta.app_label == "verification":
                eligible = "Assigned case and explicit operation, or verification staff within service rules"
            entries.append(("django." + kind, key, label, "Django auth", meta.label,
                            eligible, "; ".join(where) or locate(model),
                            "D", "privileged change/read", "admin registered" if handler else
                            "reference" if where else "no static consumer found"))
    for role in UserRole:
        entries.append(("identity", role.value, role.label, "User.role", "account", "classification",
                        locate(UserRole), "U", "role change", "not an appointment"))
    for role in OrganizationRole:
        entries.append(("membership", role.value, role.label, "OrganizationMembership", "one organization",
                        "active member", locate(OrganizationRole), "T", "membership change", "not global"))
    for name, title in TITLES.items():
        entries.append(("title", name, title.label, "staff catalog", title.department,
                        ", ".join(title.capabilities) or "none via appointment", locate(type(title)),
                        "S", "appointment change", title.status))
    for code, label in CAPABILITIES.items():
        names = [name for name, title in TITLES.items() if code in title.capabilities]
        entries.append(("staff", code, label, "staff appointment", "department/pathway",
                        ", ".join(names), "backend/apps/users/governance.py; backend/apps/users/staff_access.py",
                        "S", "appointment and decision", "domain intersection" if code.startswith("profiles.") else "catalog"))
    for service in (PermissionService, CandidateVisibilityService, PrivacyService, EntitlementService):
        for name, fn in inspect.getmembers(service, inspect.isfunction):
            entries.append(("predicate", service.__name__ + "." + name, name.replace("_", " "), service.__name__,
                            ", ".join(inspect.signature(fn).parameters), "see G1 predicate matrix",
                            locate(fn), "O", "per caller", "service" if calls[name] else "no static call found"))
    for section, actors in STAFF.items():
        entries.append(("staff.section", "management/" + section, section, "staff governance",
                        "department/pathway or highest trust", actors, "backend/apps/users/staff_views.py:Management",
                        "S", "privileged changes and inspection", "section"))
    for path, name, line in tasks:
        entries.append(("worker", f"{path}:{name}", name.replace("_", " "), "task dispatch", path,
                        "job creator or system obligation", f"{path}:{line}", "W", "execution, retry, output",
                        "verify worker-time controls separately"))
    for (route, method), (kind, guard, site, name) in routes.items():
        calls = "; ".join(leads.get((route, method), []))
        entries.append(("route", f"{method} /{route}", name or route, guard, route,
                        calls or kind, site, "D" if kind == "admin" else "O",
                        "privileged change/read" if kind == "admin" else "domain policy", kind))
    keys = Counter((r[0], r[1]) for r in entries)
    if any(n > 1 for n in keys.values()):
        raise SystemExit("Duplicate inventory key; reconcile the declarations")
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(["type", "identifier", "purpose", "source", "resource/scope", "eligibility or guard trace",
                     "enforcement/reference", "revocation rule", "audit requirement", "classification"])
    writer.writerows(sorted(entries))
    if write:
        out.write_text(output.getvalue(), encoding="utf-8", newline="\n")
    elif output.getvalue() != out.read_text(encoding="utf-8"):
        raise SystemExit("G1 inventory drift. Review changes before regenerating governance-permissions.tsv")
    print(dict(Counter(r[0] for r in entries)))
    print(dict(Counter(r[-1] for r in entries)))
