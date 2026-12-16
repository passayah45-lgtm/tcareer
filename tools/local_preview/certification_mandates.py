"""Explicit local QA evidence only. No inference from a user's other language mandates."""
from django.db import connection, transaction
from django.db.models import F
from apps.certificates.models import CertificationMandateDecision
from apps.profiles.education_models import LanguageScope
from apps.profiles.language_access import mandates


ACTIONS = {"author": ("author",), "reviewer": ("review", "evaluate"), "publisher": ("publish", "issue", "revoke")}
# Known versioned scopes checked against the original French-only fixture and
# the owner's 12 December decision. Never use this manifest outside its own DB.
MANIFEST = {
    "l17_final_qa_1212": {
        "author": ("80bbbc33-c69f-4733-8ff8-d27657b86ebf", "267449bf-10dd-41c8-9806-8ffe9d715d10"),
        "reviewer": ("ffd03bb0-1a00-4e40-b096-c6fa668f36f6", "91e9ee4d-05f7-4285-bb55-6e2e53a94cb9"),
        "publisher": ("6a48fb13-d340-481a-b5f6-f6c440e88ca1", "71d70693-53b7-45ba-9a4b-2cc773796c0e")},
    "l17_certification_qa_1211": {
        "author": ("95cc25a7-8e59-45ac-bf0d-607d083d4e34", "f1be3d8c-6313-4eb1-995b-7e1ae84875a0"),
        "reviewer": ("98c2c91c-b6d9-4b57-bfa4-4c2809203baa", "0a01b442-d863-4464-bb1f-3dc355fb6719"),
        "publisher": ("3cb7086b-f2c4-4573-b009-ab95f694dac8", "c477eb89-7d5e-4e4a-b73f-fb4c730f61ae")},
}


@transaction.atomic
def confirm_qa(*, fresh=False):
    db = connection.settings_dict
    local = db["NAME"] in MANIFEST or (fresh and db["NAME"] == "l19_quality_qa_1212")
    if db["HOST"] != "127.0.0.1" or str(db["PORT"]) != "59880" or not local:
        raise RuntimeError("Expected an isolated L17 fixture")
    for role, actions in ACTIONS.items():
        scopes = LanguageScope.objects.select_for_update(of=("self",)).filter(
            programme__language_id="fr", appointment__holder__email=role+"@l17.example.test",
            revoked_at=None, appointment_version=F("appointment__version"), appointment__state="active",
            appointment__role="academic_"+role, appointment__source="appointment")
        if not fresh:
            pk, version = MANIFEST[db["NAME"]][role]
            scopes = scopes.filter(pk=pk, appointment_version=version)
        scope = scopes.get()
        holder = scope.appointment.holder
        if not mandates(holder).filter(pk=scope.pk, appointment__accepted_at__isnull=False).exists():
            raise RuntimeError("Fixture mandate no longer current; no confirmation recorded")
        for op in actions:
            history = CertificationMandateDecision.objects.filter(scope=scope, operation=op)
            # Re-running cutover must never reinstate a revoked or re-reviewed grant.
            if history.exclude(decision="needs_review",
                    evidence="Cutover: account permission and editorial mandate are not certification evidence.").exists():
                continue
            if not holder.user_permissions.filter(content_type__app_label="certificates",
                    content_type__model="certificationrevision", codename="certify_"+op).exists():
                raise RuntimeError("Documented fixture permission no longer held; not restoring it")
            history.create(scope=scope, operation=op, decision="confirmed", language_id="fr",
                holder_id=scope.appointment.holder_id, appointment_id=scope.appointment_id,
                appointment_version=scope.appointment_version,
                evidence="Documented French L17 local QA fixture; owner-approved operation matrix, 2026-12-12.")
