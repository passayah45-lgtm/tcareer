"""Disposable PostgreSQL fixtures. The demo flag is deliberately not part of normal settings."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Permission
from django.db import IntegrityError, close_old_connections, connections, transaction
from django.utils import timezone

from apps.profiles.test_learning_languages import team, release, client, send  # noqa: F401
from apps.profiles.education_models import LanguageScope, ProfessionalCategory
from apps.users.tests.factories import UserFactory
from apps.certificates.models import CertificationStart, CertificationResult, LanguageCredential


BASE = "/api/v1/certificates/language/"
DESK = BASE+"desk/"
pytestmark = pytest.mark.django_db


def certify(scope, actions, decision="confirmed"):
    from apps.certificates.models import CertificationMandateDecision
    for action in actions:
        CertificationMandateDecision.objects.create(scope=scope, appointment=scope.appointment,
            holder_id=scope.appointment.holder_id, language_id=scope.programme.language_id,
            appointment_version=scope.appointment_version, operation=action,
            decision=decision, evidence="Explicit disposable test appointment")


@pytest.fixture
def school(team, settings):
    settings.CERTIFICATION_DEMO = True
    settings.DEPLOY_ENVIRONMENT = "test"
    settings.FRONTEND_URL = "http://127.0.0.1:3550"
    release(team)
    for person, actions in zip(team, (["author"], ["review", "evaluate"], ["publish", "issue", "revoke"])):
        certify(LanguageScope.objects.get(appointment__holder=person, programme__language_id="fr"), actions)
        person.user_permissions.add(*Permission.objects.filter(content_type__app_label="certificates",
            codename__in=["certify_"+action for action in actions]))
    return team


def blueprint(r):
    return dict(language="fr", title="Échanges", description="Synthetic QA", kind="proficiency",
                level="Discovery", threshold=70, attempts=2, reviewer=str(r.pk),
                skills=[dict(skill="reading", weight=100, minimum=60, prompt="Bonjour ?",
                             options=["Hello", "Goodbye"], correct_index=0)])


@pytest.mark.parametrize("codes", [("fr",), ("en",), ("fr","en")],
                         ids=["french-only","english-only","explicitly-multilingual"])
def test_independent_certification_responsibilities(school, codes):
    from apps.profiles.education_models import LearningLanguage
    from apps.profiles.language_access import scopes
    a, r, p, learner = school
    for actor, capability, operations in ((a,"author",{"author"}), (r,"review",{"review","evaluate"}),
                                          (p,"publish",{"publish","issue","revoke"})):
        appointment = actor.staff_appointments.get()
        if "fr" not in codes:
            LanguageScope.objects.filter(appointment=appointment).update(revoked_at=timezone.now())
        if "en" in codes:
            scope = LanguageScope.objects.create(appointment=appointment, appointment_version=appointment.version,
                                                 programme=LearningLanguage.objects.get(language_id="en"))
            certify(scope, operations)
        assert scopes(actor, "en")[capability] == {""}  # Separate ordinary editorial appointment.
        desk = client(actor).get(DESK).data
        assert {s["code"]:set(s["actions"]) for s in desk["responsibilities"]} == {code:operations for code in codes}
        assert {s["code"] for s in desk["languages"]} == (set(codes) if actor == a else set())
    for code, level in (("fr","Discovery"),("en","A1")):
        data = dict(blueprint(r), language=code, level=level)
        response = send(client(a), DESK, data, 201 if code in codes else 403)
        if code not in codes:
            continue
        pk = response["id"]
        post(a, "decision", pk, action="submit")
        post(a, "decision", pk, 403, action="approve")
        post(p, "decision", pk, 403, action="approve")
        post(r, "decision", pk, action="approve")
        post(r, "decision", pk, 403, action="publish")
        post(p, "decision", pk, action="publish")
    assert {s["code"] for s in client(learner).get(BASE).data["programmes"]} == set(codes)


def post(actor, op, pk, status=200, **data):
    return send(client(actor), BASE+op+"/"+str(pk)+"/", data, status)


def publish(school, **changes):
    a, r, p, _ = school
    row = send(client(a), DESK, {**blueprint(r), **changes}, 201)
    for actor, action in ((a, "submit"), (r, "approve"), (p, "publish")):
        post(actor, "decision", row["id"], action=action)
    return row["id"]


def attempt(school, choice=0):
    l = school[-1]
    pk = publish(school)
    key = post(l, "start", pk, ordinal=1)["id"]
    assert key == post(l, "start", pk, ordinal=1)["id"]
    record = client(l).get(BASE)
    assert b"correct_index" not in record.content and b"rubric" not in record.content
    answers = {record.data["history"][0]["tasks"][0]["id"]: choice}
    post(l, "submit", key, answers=answers)
    post(l, "submit", key, answers=answers)
    return pk, key


def test_assignment_language_and_revocation(school):
    a, r, p, l = school
    assert client(None).get(BASE).status_code == 401
    assert client(p).get(BASE).status_code == 403
    assert client(l).get(DESK).status_code == 403
    data = blueprint(r)
    send(client(a), DESK, dict(data, language="en"), 403)
    send(client(a), DESK, dict(data, reviewer=str(a.pk)), 403)
    send(client(a), DESK, dict(data, level="Unapproved"), 400)
    pk = send(client(a), DESK, data, 201)["id"]
    post(p, "decision", pk, 409, action="publish")
    post(a, "decision", pk, action="submit")
    post(a, "decision", pk, 403, action="approve")
    post(p, "decision", pk, 403, action="approve")
    post(r, "decision", pk, action="return", remarks="Private correction")
    publish(school, previous=str(pk))
    assert b"Private correction" not in client(l).get(BASE).content
    c = client(r)
    assert c.get(DESK).status_code == 200
    LanguageScope.objects.filter(appointment__holder=r).update(revoked_at=timezone.now())
    assert c.get(DESK).status_code == 403
    assert not c.get("/api/v1/staff/workspaces/").data["navigation"]["certification_desk"]


def test_no_incomplete_result_retake_limit(school):
    a, r, p, l = school
    pk, key = attempt(school, 1)
    post(p, "outcome", key, 409, action="issue")
    key = post(l, "start", pk, ordinal=2)["id"]
    post(l, "submit", key, 400, answers={})
    post(p, "outcome", key, 409, action="issue")
    post(l, "start", pk, 409, ordinal=3)
    assert not LanguageCredential.objects.exists()


def test_human_marking_and_unavailable(school):
    a, r, p, l = school
    task = dict(skill="writing", prompt="Compose a greeting", rubric="QA greeting", weight=100, minimum=85)
    pk = publish(school, skills=[task])
    key = post(l, "start", pk, ordinal=1)["id"]
    item = client(l).get(BASE).data["history"][0]["tasks"][0]
    post(l, "submit", key, answers={item["id"]:"Private writing"})
    assert not CertificationResult.objects.exists()
    assert b"Private writing" not in client(p).get(DESK).content
    assert b"Private writing" in client(r).get(DESK).content
    post(p, "outcome", key, 409, action="issue")
    marks = dict(action="evaluate", marks={"writing":80}, remarks="Private reviewer rationale")
    post(a, "outcome", key, 403, **marks)
    post(r, "outcome", key, **marks)
    assert not CertificationResult.objects.get().passed
    post(r, "outcome", key, 409, **marks)
    media = publish(school, skills=[dict(task, skill="speaking")])
    post(l, "start", media, 403, ordinal=1)


def test_award_history_pdf_and_revocation(school, settings):
    a, r, p, l = school
    pk, key = attempt(school)
    stranger = UserFactory(role="student")
    post(stranger, "submit", key, 404, answers={})
    post(a, "outcome", key, 403, action="issue")
    post(p, "outcome", key, action="issue")
    award = LanguageCredential.objects.get()
    link = BASE+f"pdf/{key}/"
    assert client(stranger).get(link).status_code == 404
    assert client(stranger).get(BASE).data["history"] == []
    with patch("apps.certificates.document.render", return_value=b"%PDF-test"):
        assert client(l).get(link).content == b"%PDF-test"
    public = "/api/v1/certificates/verify/"+award.cert_number+"/"
    before = client(None).get(public)
    assert before.status_code == 200 and before.data["certificate"]["demonstration"]
    assert l.email.encode() not in before.content and b"correct_index" not in before.content
    assert before.data["certificate"]["student_name"] == "Name withheld"
    l.full_name = "Changed"
    l.save()
    publish(school, previous=str(pk), title="Revised", threshold=90)
    assert client(None).get(public).data == before.data
    for model in (LanguageCredential, CertificationResult, CertificationStart):
        with pytest.raises(IntegrityError), transaction.atomic():
            model.objects.update(updated_at=timezone.now())
    post(a, "outcome", key, 403, action="revoke", remarks="Private reason")
    post(p, "outcome", key, 400, action="revoke")
    post(p, "outcome", key, action="revoke", remarks="Private reason")
    response = client(None).get(public)
    assert response.status_code == 404 and response.data["outcome"] == "revoked"
    assert b"Private reason" not in response.content and client(l).get(link).status_code == 404
    settings.DEPLOY_ENVIRONMENT = "production"
    assert client(None).get(public).data["outcome"] == "unknown"
    assert client(p).get(DESK).status_code == 403


def test_prerequisite_and_professional(school):
    a,r,p,l = school
    pk,key = attempt(school)
    category = ProfessionalCategory.objects.create(name="Local communication")
    next_id = publish(school, prerequisite=str(pk), kind="professional", category=str(category.pk))
    post(l, "start", next_id, 403, ordinal=1)
    post(p, "outcome", key, action="issue")
    post(l, "start", next_id, ordinal=1)
    post(p, "outcome", key, action="revoke", remarks="Synthetic withdrawal")
    post(l, "start", next_id, 403, ordinal=1)


@pytest.mark.django_db(transaction=True)
def test_concurrent_award(school):
    a,r,p,l = school
    _,key = attempt(school)
    barrier = Barrier(2)

    def issue(_):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            post(p, "outcome", key, action="issue")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(issue, range(2)))
    assert LanguageCredential.objects.count() == 1


def test_tenant_membership_never_substitutes_for_certification(school):
    from apps.organizations.models import Organization, OrganizationMembership
    a, r, p, l = school
    _, key = attempt(school)
    other = UserFactory(role="company_admin", is_staff=True)
    for person, role in ((l, "student"), (other, "company_admin")):
        org = Organization.objects.create(name="QA " + role, organization_type="company")
        OrganizationMembership.objects.create(organization=org, user=person, role=role)
    other.user_permissions.add(*p.user_permissions.all())
    assert client(other).get(DESK).status_code == 403
    post(other, "outcome", key, 403, action="issue")
    c = client(p)
    assert c.get(DESK).status_code == 200
    grant = p.user_permissions.get(codename="certify_issue")
    p.user_permissions.remove(grant)
    send(c, BASE+f"outcome/{key}/", {"action":"issue"}, 403)
    p.user_permissions.add(grant)
    p.staff_appointments.update(state="suspended")
    send(c, BASE+f"outcome/{key}/", {"action":"issue"}, 403)
    assert not LanguageCredential.objects.exists()


def test_submission_freeze_and_withdrawal(school):
    a, r, p, l = school
    pk, key = attempt(school)
    q = CertificationStart.objects.get().blueprint["skills"][0]
    post(l, "submit", key, 409, answers={q["id"]:1})
    assert CertificationResult.objects.get().percentage == 100
    post(p, "decision", pk, action="withdraw", remarks="Private QA decision")
    post(p, "outcome", key, 409, action="issue")
    post(l, "start", pk, 404, ordinal=1)
    post(p, "decision", pk, action="archive")
    assert client(l).get(BASE).data["history"][0]["percentage"] == 100


def test_negative_projection_controls(school):
    from copy import deepcopy
    from django.db import connection
    assert connection.settings_dict["NAME"].startswith("test_")
    a, r, p, l = school
    pk = publish(school)
    post(l, "start", pk, ordinal=1)

    def verify(payload, foreign, navigation):
        assert set(payload["history"][0]["tasks"][0]) == {"id", "skill", "prompt", "options"}
        assert foreign["history"] == []
        assert not navigation["certification_desk"]

    def capture():
        return (client(l).get(BASE).data, client(UserFactory(role="student")).get(BASE).data,
                client(l).get("/api/v1/staff/workspaces/").data["navigation"])

    original = capture()
    verify(*original)
    for fault in ("key", "owner", "workspace"):
        learner, foreign, navigation = deepcopy(original)
        if fault == "key":
            learner["history"][0]["tasks"][0]["correct_index"] = 0
        elif fault == "owner":
            foreign["history"] = learner["history"]
        else:
            navigation["certification_desk"] = True
        with pytest.raises(AssertionError):
            verify(learner, foreign, navigation)
    verify(*capture())


def test_weighted_human_pass_and_immutable_evidence(school):
    a, r, p, l = school
    objective = blueprint(r)["skills"][0]
    objective.update(weight=40, minimum=100)
    writing = dict(skill="writing", prompt="Write a greeting.", rubric="Local rubric only",
                   weight=60, minimum=65)
    pk = publish(school, skills=[objective, writing], threshold=79)
    key = post(l, "start", pk, ordinal=1)["id"]
    tasks = client(l).get(BASE).data["history"][0]["tasks"]
    answers = {tasks[0]["id"]:0, tasks[1]["id"]:"Bonjour !"}
    post(l, "submit", key, answers=answers)
    assessment = dict(action="evaluate", marks={"writing":65}, remarks="Met the local rubric")
    post(r, "outcome", key, **assessment)
    post(p, "outcome", key, action="issue")
    result = CertificationResult.objects.get()
    assert result.passed and result.percentage == 79
    assert result.scores == {"reading":100, "writing":65} and result.evaluator == r
    assert result.submission.responses == answers
    assert "Met the local rubric" not in client(l).get(BASE).content.decode()
    assert not client(l).get(BASE).data["programmes"][0]["register"]
    post(l, "start", pk, 409, ordinal=2)


@pytest.mark.django_db(transaction=True)
def test_racing_starts_and_submissions(school):
    a, r, p, l = school
    pk = publish(school)

    def compete(fn):
        barrier = Barrier(2)

        def run(value):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return fn(value)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            return list(pool.map(run, (0, 1)))

    starts = compete(lambda _: post(l, "start", pk, ordinal=1)["id"])
    assert starts[0] == starts[1]
    start = CertificationStart.objects.get()
    question = start.blueprint["skills"][0]["id"]
    statuses = compete(lambda index: client(l).post(BASE+f"submit/{start.pk}/",
        {"answers": {question:index}}, format="json").status_code)
    assert sorted(statuses) == [200,409]
    first = statuses.index(200)
    saved = CertificationResult.objects.get()
    assert saved.passed == (first == 0)
    assert saved.submission.responses == {question:first}


def test_two_frameworks_require_separate_live_mandates(school):
    from apps.profiles.education_models import LearningLanguage
    a, r, p, l = school
    fr = publish(school)
    en = LearningLanguage.objects.get(language_id="en")
    data = dict(blueprint(r), language="en", level="A1", title="Local greeting task")
    send(client(a), DESK, data, 403)
    for actor in (a, r, p):
        appointment = actor.staff_appointments.get()
        scope = LanguageScope.objects.create(appointment=appointment, appointment_version=appointment.version,
                                             programme=en)
        certify(scope, {a: ["author"], r: ["review"], p: ["publish"]}[actor])
        if actor == a:
            send(client(a), DESK, data, 403)  # Reviewer still lacks the second mandate.
    send(client(a), DESK, dict(data, level="Discovery"), 400)
    pk = send(client(a), DESK, data, 201)["id"]
    post(a, "decision", pk, action="submit")
    grant = LanguageScope.objects.get(appointment__holder=r, programme=en)
    grant.revoked_at = timezone.now()
    grant.save()
    post(r, "decision", pk, 403, action="approve")
    assert all(row["code"] == "fr" for row in client(r).get(DESK).data["records"])
    assert [row["id"] for row in client(l).get(BASE).data["programmes"]] == [fr]
    assert client(a).get(DESK).data["records"][0]["scale"] == "CEFR"
    assert client(l).get(BASE).data["programmes"][0]["scale"] == "QA only"


def test_editorial_only_second_language_and_independent_operations(school):
    from apps.profiles.education_models import LearningLanguage
    from apps.certificates.standards import grants
    a, r, p, learner = school
    for actor in (a, r, p):
        ap = actor.staff_appointments.get()
        LanguageScope.objects.create(appointment=ap, appointment_version=ap.version,
                                     programme=LearningLanguage.objects.get(language_id="en"))
        assert set(grants(actor)) == {"fr"}
    send(client(a), DESK, dict(blueprint(r), language="en", level="A1"), 403)
    row, key = attempt(school)
    scope = LanguageScope.objects.get(appointment__holder=p, programme__language_id="fr")
    certify(scope, ["issue"], "revoked")
    post(p, "outcome", key, 403, action="issue")
    assert set(grants(p)["fr"]) == {"publish", "revoke"}
    certify(scope, ["issue"])
    post(p, "outcome", key, action="issue")
    certify(scope, ["revoke"], "needs_review")
    post(p, "outcome", key, 403, action="revoke", remarks="Local QA")
    assert LanguageCredential.objects.filter(revision_id=row, learner=learner, revocation__isnull=True).exists()
    rs = LanguageScope.objects.get(appointment__holder=r, programme__language_id="fr")
    certify(rs, ["evaluate"], "revoked")
    assert grants(r) == {"fr":["review"]}
    post(r, "outcome", key, 403, action="evaluate", marks={"writing":90}, remarks="QA")


@pytest.mark.parametrize("state", ["suspended", "revoked", "expired", "new_version"])
def test_existing_session_loses_mandate_after_appointment_change(school, state):
    from uuid import uuid4
    a = school[0]
    c = client(a)
    assert c.get(DESK).status_code == 200
    ap = a.staff_appointments.get()
    if state == "new_version":
        ap.version = uuid4()
        ap.save()
        old = LanguageScope.objects.get(appointment=ap)
        LanguageScope.objects.create(appointment=ap, appointment_version=ap.version, programme=old.programme)
    else:
        ap.state = state
        ap.save()
    assert c.get(DESK).status_code == 403
    assert not c.get("/api/v1/staff/workspaces/").data["navigation"]["certification_desk"]


def test_cutover_flags_do_not_certify_or_rewrite_history(school):
    from importlib import import_module
    from types import SimpleNamespace
    from django.apps import apps
    from django.db import connection
    from apps.certificates.models import CertificationMandateDecision, CertificationDecision
    from apps.certificates.standards import grants
    from apps.profiles.education_models import LearningLanguage
    a, r, p, learner = school
    row, key = attempt(school)
    post(p, "outcome", key, action="issue")
    ap = a.staff_appointments.get()
    scope = LanguageScope.objects.create(appointment=ap, appointment_version=ap.version,
                                         programme=LearningLanguage.objects.get(language_id="en"))
    def history():
        return [list(model.objects.order_by("pk").values()) for model in
                (CertificationDecision, CertificationResult, LanguageCredential, LanguageScope, type(ap))]
    before = history()
    import_module("apps.certificates.migrations.0003_scoped_certification_mandates").flag_legacy(
        apps, SimpleNamespace(connection=connection))
    marker = CertificationMandateDecision.objects.get(scope=scope)
    assert marker.operation == "author" and marker.decision == "needs_review" and "en" not in grants(a)
    assert before == history()
    for change in (lambda: CertificationMandateDecision.objects.filter(pk=marker.pk).update(decision="confirmed"),
                   lambda: marker.delete()):
        with pytest.raises(IntegrityError), transaction.atomic():
            change()


def test_preparation_language_options_are_scoped_independently_of_publication(school):
    from apps.profiles.education_models import LearningLanguage
    author, reviewer, _, learner = school
    french = LearningLanguage.objects.get(language_id="fr")
    french.state = "preparation"
    french.save(update_fields=["state"])
    english = LearningLanguage.objects.get(language_id="en")

    def options():
        return {item["code"]: item["framework"] for item in client(author).get(DESK).data["languages"]}

    assert options() == {"fr": french.framework.name}
    draft = send(client(author), DESK, blueprint(reviewer), 201)
    assert draft["state"] == "draft" and not client(learner).get(BASE).data["programmes"]
    appointment = author.staff_appointments.get()
    scope = LanguageScope.objects.create(appointment=appointment, appointment_version=appointment.version, programme=english)
    certify(scope, ["author"])
    assert options() == {"fr": french.framework.name, "en": english.framework.name}
    LanguageScope.objects.filter(appointment=appointment, programme=french).update(revoked_at=timezone.now())
    assert options() == {"en": english.framework.name}
    assert client(author).get(DESK).data["records"] == []
    send(client(author), DESK, blueprint(reviewer), 403)
    assert client(learner).get(DESK).status_code == 403
