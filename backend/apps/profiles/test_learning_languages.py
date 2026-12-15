"""PostgreSQL contracts for the shared L21 surface. All identities are synthetic."""
from copy import deepcopy
from unittest.mock import patch

import pytest
from django.conf import settings
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.utils import timezone

from apps.geo.models import Currency, Language
from apps.users.staff_models import StaffAppointment, StaffDepartment, StaffIdentityDecision
from apps.users.tests.factories import UserFactory
from apps.profiles.education_models import AcademicItem, LanguageScope, LearningLanguage, PracticeAttempt, ProfessionalCategory
from apps.profiles.models import InstructorProfile, LearnerLanguageProfile
from apps.profiles.test_academic_library import CONTENT
from apps.profiles.test_trial_booking import client

pytestmark = pytest.mark.django_db
BASE = "/api/v1/learning/"
MANAGE = BASE + "manage/"
FR = BASE + "fr/"
DESK = FR + "study/academic/desk/"
LIB = FR + "study/academic/library/"
PLAN = {"goal": "conversation", "skills": ["grammar"], "current_level": None,
        "target_level": "Discovery", "is_primary": True, "weekly_sessions": 2}


def send(c, path, data, expected=200, method="post"):
    response = getattr(c, method)(path, data, format="json")
    assert response.status_code == expected, (path, response.status_code, response.data)
    return response.data


@pytest.fixture
def team():
    Language.objects.get_or_create(code="en", defaults={"name_en":"English", "name_local":"English",
                                                       "is_content_language":True})
    call_command("initialize_learning_languages")
    dept, _ = StaffDepartment.objects.get_or_create(code="academic", defaults={"name": "Academic"})
    root = UserFactory()
    users = []
    for role in ("academic_author", "academic_reviewer", "academic_publisher"):
        actor = UserFactory(role="mentor", is_email_verified=True)
        StaffIdentityDecision.objects.create(holder=actor, verifier=root, status="verified",
            method="in_person", local_qa=bool(getattr(settings, "CLASSROOM_LOCAL", False)))
        appointment = StaffAppointment.objects.create(holder=actor, issuer=root, state="active",
            role=role, department=dept, accepted_at=timezone.now())
        LanguageScope.objects.create(appointment=appointment, appointment_version=appointment.version,
            programme=LearningLanguage.objects.get(language_id="fr"), review_offers=role=="academic_reviewer")
        users.append(actor)
    publisher = users[-1]
    publisher.user_permissions.add(Permission.objects.get(content_type__app_label="profiles",
                                                         codename="manage_learning_languages"))
    scale = send(client(publisher), MANAGE, {"name":"QA only", "levels":["Discovery", "Independent"]}, 201)
    configure(publisher, "preparation", scale["id"])
    return (*users, UserFactory(role="student"))


def configure(actor, state, scale=None):
    c = client(actor)
    row = next(item for item in c.get(MANAGE).data["languages"] if item["code"]=="fr")
    return send(c, MANAGE, dict(code="fr", display_name="French", native_name="Français", script="Latin",
        description="QA", direction="ltr", state=state, position=1,
        framework_id=scale or row["framework_id"], version=row["version"]))


def draft(actor, categories=None, **fields):
    data = deepcopy(CONTENT)
    data.update(fields)
    data.update(title="QA : Bonjour", level="Discovery", professional_categories=categories or [])
    data["definition"]["content"]["questions"][0].update(prompt="Bon__ !", expected=["jour"],
                                                           ignore_case=False, normalize_spaces=False)
    return send(client(actor), DESK, {"kind":"resource", "content":data}, 201)


def act(actor, row, action, expected=200):
    return send(client(actor), DESK+str(row["id"])+"/", dict(token=row["token"], action=action), expected)


def release(team, categories=None, **fields):
    a, r, p, _ = team
    item = act(p, act(r, act(a, draft(a, categories, **fields), "submit"), "approve"), "publish")
    configure(p, "published")
    return item


def test_seed_and_configuration(team):
    a, r, p, learner = team
    c = client(p)
    assert LearningLanguage.objects.count() == 11
    for actor in (learner, a, r, UserFactory(is_staff=True)):
        assert client(actor).get(MANAGE).status_code == 403
        send(client(actor), MANAGE, {}, 403)
    for path in (MANAGE, FR+"plan/", DESK, LIB, FR+"teaching-offer/"):
        assert client(None).get(path).status_code == 401
    version = LearningLanguage.objects.get(language_id="fr").version
    call_command("initialize_learning_languages")
    assert LearningLanguage.objects.get(language_id="fr").version == version
    assert all(not item["available"] for item in client(None).get(BASE+"languages/").data["results"]
               if item["code"] != "en")
    values = dict(code="sus", display_name="Susu", native_name="Sosoxui", direction="ltr",
                  script="Latin", position=22, state="configured", description="", framework_id=None)
    result = send(c, MANAGE, values, 201)
    send(c, MANAGE, values, 409)
    send(c, MANAGE, dict(values, state="archived", version=result["version"]))
    assert Language.objects.get(code="sus").is_ui_language is False
    assert not client(learner).get(FR+"plan/").status_code == 200
    StaffAppointment.objects.filter(holder=p).update(state="suspended")
    assert c.get(MANAGE).status_code == 403


def test_language_and_responsibility(team):
    a, r, p, learner = team
    item = draft(a)
    reviewer = client(r)
    assert client(a).get(DESK+str(item["id"])+"/").data["commands"] == ["save","submit"]
    send(reviewer, DESK, {"kind":"resource","content":CONTENT}, 403)
    assert client(learner).get(FR+"study/academic/options/").status_code == 403
    assert reviewer.get(DESK+str(item["id"])+"/").status_code == 404
    assert client(a).get(FR+"study/academic/options/").data["levels"] == ["Discovery", "Independent"]
    assert client(learner).get(DESK).status_code == 403
    assert reviewer.get(BASE+"es/study/academic/desk/").status_code == 403
    assert client(a).get("/api/v1/english/study/academic/desk/").data["count"] == 0
    sent = act(a, item, "submit")
    act(a, sent, "approve", 403)
    act(p, sent, "approve", 403)
    assert reviewer.get(DESK).data["count"] == 1
    LanguageScope.objects.filter(appointment__holder=r).update(revoked_at=timezone.now())
    assert reviewer.get(DESK).status_code == 403
    act(r, sent, "approve", 403)
    assert AcademicItem.objects.get(pk=item["id"]).state == "submitted"


def test_learning_isolation(team):
    a, r, p, learner = team
    category = ProfessionalCategory.objects.create(name="QA healthcare")
    item = release(team, [str(category.pk)])
    c = client(learner)
    outsider = client(UserFactory(role="student"))
    detail = LIB+str(item["id"])+"/"
    assert c.get(LIB).data["count"] == 1
    assert c.get("/api/v1/english/study/academic/library/"+str(item["id"])+"/").status_code == 404
    assert client(r).get(DESK+str(item["id"])+"/editions/1/").status_code == 200
    assert c.get(DESK+str(item["id"])+"/editions/1/").status_code == 403
    result = c.get(detail).data
    assert "Private guide" not in str(result) and "expected" not in str(result)
    assert c.get(FR+"plan/").data["subjects"][0]["id"] == category.pk
    old = LearnerLanguageProfile.objects.create(user=learner, language_id="en", goal="business",
        target_level="B2", current_level="A1", timezone="UTC", is_primary=True)
    send(c, FR+"plan/", dict(PLAN, target_level="B2"), 400, "put")
    send(c, FR+"plan/", PLAN, method="put")
    old.refresh_from_db()
    assert (old.is_primary, old.goal, old.current_level) == (False,"business","A1")
    assert outsider.get(FR+"plan/").data["profile"] is None
    start = FR+"study/practice/"+str(result["practice"])+"/start/"
    assert c.get(start).status_code == 200
    assert client(a).get(start).status_code == 403
    send(client(a), start, {}, 403)
    assert client(a).get(FR+"study/attempts/").status_code == 403
    send(client(a), FR+"plan/", PLAN, 403, "put")
    attempt = send(c, start, {})
    path = FR+"study/attempts/"+str(attempt["id"])+"/"
    assert outsider.get(path).status_code == 404
    assert c.get(path.replace(FR, "/api/v1/english/")).status_code == 404
    answer = dict(version=attempt["version"], submit=True, answers=["jour"])
    send(outsider, path, answer, 404, "put")
    send(c, path, answer, method="put")
    assert c.get(path).data["result"]["correct"] == 1
    assert c.get(FR+"study/attempts/").data["count"] == 1
    assert c.get("/api/v1/english/study/attempts/").data["count"] == 0
    assert c.get(FR+"plan/").data["completed"] == 1
    assert outsider.get(FR+"plan/").data["completed"] == 0
    configure(p, "unavailable")
    assert c.get(detail).status_code == 404
    assert PracticeAttempt.objects.get(pk=attempt["id"]).result["correct"] == 1
    configure(p, "published")
    assert c.get(path).data["submitted"]


def test_independent_offer(team):
    _, r, p, learner = team
    release(team)
    Currency.objects.get_or_create(code="USD", defaults={"name":"Dollar"})
    teacher = UserFactory(role="instructor")
    InstructorProfile.objects.update_or_create(user=teacher, defaults={"verification_status":"verified"})
    c, reviewer = client(teacher), client(r)
    data = dict(display_name="QA", biography="French lessons", qualifications="QA only", experience_years=3,
                levels=["Discovery"], specializations=["business"], trial_minutes=25, price=12,
                currency="USD", timezone="UTC", opted_in=True)
    mine, queue = FR+"teaching-offer/", FR+"reviews/offers/"
    assert client(learner).get(mine).status_code == 403
    assert client(learner).get(queue).status_code == 403
    send(client(learner), mine, data, 403, "put")
    assert client(None).get(FR+"options/").data["levels"] == ["Discovery","Independent"]
    row = send(c, mine, data, method="put")
    nav = c.get(DIRECTORY).data["navigation"]
    assert nav["home"] == "/language-learning/languages/fr/offer"
    assert nav["links"] == {"Course instructor": "/instructor/dashboard", "Language teaching": nav["home"],
                            "AI evaluation": "/ai/reviewer"}
    assert not nav["language_learner"]
    assert c.get(PROFILE).status_code == 403
    assert c.get("/api/v1/courses/mine/").status_code == 200
    other = client(UserFactory(role="instructor"))
    assert not other.get(mine).data
    send(other, mine+"publish/", {"edit_token":row["edit_token"]}, 404)
    assert client(None).get(FR+"teachers/"+row["id"]+"/").status_code == 404
    assert c.get(mine).data["id"] == row["id"]
    assert not c.get("/api/v1/english/teaching-offer/").data
    decision = dict(revision=reviewer.get(queue).data["results"][0]["revision"], decision="approve")
    send(client(p), queue+row["id"]+"/", decision, 403)
    send(reviewer, queue+row["id"]+"/", decision)
    send(c, mine+"publish/", {"edit_token":c.get(mine).data["edit_token"]})
    public = client(None)
    assert public.get(FR+"teachers/?currency=USD&max_price=12&level=Discovery").data["count"] == 1
    assert public.get(FR+"teachers/?currency=USD&max_price=11").data["count"] == 0
    assert public.get(FR+"teachers/"+row["id"]+"/").status_code == 200
    assert public.get("/api/v1/english/teachers/"+row["id"]+"/").status_code == 404


def test_scope_negative_control(team):
    from apps.profiles.language_access import scopes
    _, reviewer, _, learner = team

    def denied():
        assert client(learner).get(DESK).status_code == 403

    denied()
    with patch("apps.profiles.academics.scopes", return_value=scopes(reviewer, "fr")):
        with pytest.raises(AssertionError):
            denied()
    denied()


def test_shared_category_protected_file_and_scope(team):
    from apps.courses.models import ResourceLibraryItem
    from apps.profiles.test_academic_library import publish
    a, _, _, learner = team
    category = ProfessionalCategory.objects.create(name="QA Healthcare")
    ids = [str(category.pk)]
    file = ResourceLibraryItem.objects.create(owner=a, title="Worksheet", storage_key="original/qa.pdf",
        visibility="public", review_status="approved", malware_scan_status="clean")
    item = release(team, ids, attachment=str(file.pk))
    en = publish(team, data={**CONTENT, "professional_categories":ids})
    assert ProfessionalCategory.objects.filter(name=category.name).count() == 1
    for entry in (item, en):
        assert AcademicItem.objects.get(pk=entry["id"]).live.content["professional_categories"] == ids
    path = LIB + str(item["id"]) + "/file/"
    c = client(learner)
    with patch("apps.profiles.academics.ResourceLibraryService.download", return_value="/qa") as download:
        assert c.get(path).status_code == 200
        assert client(None).get(path).status_code == 401
        assert c.get(path.replace(FR, "/api/v1/english/")).status_code == 404
        file.malware_scan_status = "pending"
        file.save()
        assert c.get(path).status_code == 404
        download.assert_called_once()

    from apps.courses.models import CourseReview, Enrollment
    from apps.courses.tests.factories import PublishedCourseFactory
    _, reviewer, publisher, _ = team
    course = PublishedCourseFactory(title="QA French for healthcare", price=0)
    CourseReview.objects.create(course=course, status="approved", reviewer=reviewer)
    assert not c.get(FR+"plan/").data["courses"]
    practice = c.get(LIB+str(item["id"])+"/").data["practice"]
    meta = {k:CONTENT[k] for k in ("skills","pathway","objective","licence","source")}
    content = dict(meta, level="Discovery", title="QA French", audience="Adults", completion="Practise",
        professional_categories=ids, professional_courses=[str(course.pk)],
        modules=[dict(title="Salutations", objective="Greet a patient", resources=[str(practice)])])
    curriculum = send(client(a), DESK, dict(kind="curriculum", content=content), 201)
    approved = act(reviewer, act(a, curriculum, "submit"), "approve")
    assert not c.get(FR+"plan/").data["courses"]
    live = act(publisher, approved, "publish")
    assert c.get(FR+"plan/").data["courses"] == [dict(title=course.title, slug=course.slug)]
    assert not c.get(BASE+"en/plan/").data["courses"]
    assert not Enrollment.objects.filter(user=learner, course=course).exists()
    act(publisher, live, "archive")
    assert not c.get(FR+"plan/").data["courses"]


def test_organization_and_appointment_version(team):
    from apps.organizations.models import Organization, OrganizationMembership
    from uuid import uuid4
    a, reviewer, _, learner = team
    other = UserFactory(role="student")
    for name, person in (("one", learner), ("two", other)):
        org = Organization.objects.create(name=name, slug=name, organization_type="company", status="active")
        OrganizationMembership.objects.create(user=person, organization=org, role="company_admin")
    release(team)
    send(client(learner), FR+"plan/", PLAN, method="put")
    outside = client(other)
    assert outside.get(FR+"plan/?user="+str(learner.pk)).data["profile"] is None
    assert outside.get(MANAGE).status_code == 403
    item = act(a, draft(a), "submit")
    act(other, item, "approve", 403)
    StaffAppointment.objects.filter(holder=reviewer).update(version=uuid4())
    act(reviewer, item, "approve", 403)
    assert AcademicItem.objects.get(pk=item["id"]).state == "submitted"

DIRECTORY = "/api/v1/staff/workspaces/"
PROFILE = "/api/v1/profiles/me/languages/en/"


def test_directory_separates_appointments_from_participation(team):
    author, reviewer, publisher, learner = team
    for user in (author, reviewer, publisher):
        c = client(user)
        nav = c.get(DIRECTORY).data["navigation"]
        assert nav["manage_languages"] == (user == publisher)
        assert nav["languages"]["fr"]["review"] == (user == reviewer)
        assert nav["home"] == "/language-learning/academic"
        assert not nav["language_learner"]
        assert c.get(PROFILE).status_code == 403
        send(c, PROFILE, {}, 403, "put")
        assert not LearnerLanguageProfile.objects.filter(user=user).exists()
    c = client(publisher)
    assert set(c.get(DIRECTORY).data["navigation"]["links"]) == {"Academic publishing", "Professional categories"}
    assert client(learner).get(PROFILE).status_code == 200
    assert client(learner).get(DIRECTORY).data["navigation"]["language_learner"]
    StaffAppointment.objects.filter(holder=publisher).update(state="suspended")
    nav = c.get(DIRECTORY).data["navigation"]
    assert not nav["languages"] and not nav["links"] and not nav["manage_languages"]
    assert c.get(MANAGE).status_code == 403
    assert c.get(DESK).status_code == 403


LOCAL = dict(display_name="N’Ko QA", native_name="ߒߞߏ", direction="rtl", script="Nko",
             position=12, state="configured", description="", framework_id=None)


def test_automatic_language_route_preserved(team):
    c = client(team[2])
    result = send(c, MANAGE, dict(LOCAL, code=""), 201)
    code = result["code"]
    assert code.startswith("x-") and len(code) == 10
    saved = send(c, MANAGE, dict(LOCAL, code=code, version=result["version"], state="archived"))
    assert saved["code"] == code and saved["native"] == LOCAL["native_name"]
    send(c, MANAGE, dict(LOCAL, display_name="  N’KO   qa"), 400)
    send(c, MANAGE, dict(LOCAL, display_name="Distinct", code=code), 400)
    send(c, MANAGE, dict(LOCAL, display_name="Distinct", code="manage"), 400)
    other = send(c, MANAGE, dict(LOCAL, display_name="N’Ko QA II"), 201)
    assert other["code"] != code


@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicate_language(team):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections
    barrier = Barrier(2)

    def create(_):
        try:
            c = client(type(team[2]).objects.get(pk=team[2].pk))
            barrier.wait(timeout=10)
            return c.post(MANAGE, LOCAL, format="json").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, range(2))) == [201, 400]
    assert LearningLanguage.objects.filter(display_name=LOCAL["display_name"]).count() == 1


def test_tenant_navigation_tracks_each_operation_and_revocation(team):
    from apps.organizations.models import Organization, OrganizationMembership, OrganizationRecruiterEntitlement
    actor = team[3]
    c = client(actor)
    memberships = []
    for role in ("recruiter", "report_viewer", "company_admin"):
        org = Organization.objects.create(name=role, slug=role, organization_type="company", status="active")
        memberships.append(OrganizationMembership.objects.create(user=actor, organization=org, role=role))
    search, report, manage = (m.organization for m in memberships)
    OrganizationRecruiterEntitlement.objects.create(
        organization=search, can_post_jobs=False, can_search_candidates=True)
    nav = c.get(DIRECTORY).data["navigation"]
    assert nav["home"] == "/dashboard"
    assert set(nav["links"]) == {"Organization", "Recruiting", "Learning"}
    assert set(nav["tenants"]["Organization"]) == {report.pk, manage.pk}
    assert nav["tenants"]["import"] == nav["tenants"]["jobs"] == [manage.pk]
    assert nav["tenants"]["Recruiting"] == [search.pk]
    path = f"/api/v1/jobs/organizations/{search.pk}/dashboard/"
    assert c.get(path).status_code == 200
    OrganizationMembership.objects.filter(user=actor).update(status="removed")
    after = c.get(DIRECTORY).data["navigation"]
    assert after["links"] == {"Learning": "/dashboard"}
    assert not any(after["tenants"].values())
    assert c.get(path).status_code in (403, 404)
    assert c.get(PROFILE).status_code == 200


@pytest.mark.parametrize("app,grant,expected", [
    ("profiles", "review_english_offer", {"offers"}),
    ("assessments", "add_placementform", {"author"}),
    ("assessments", "review_english_placement", {"review", "activate"}),
])
def test_independent_review_workspaces(team, app, grant, expected):
    actor = UserFactory(role="mentor")
    actor.user_permissions.add(Permission.objects.get(content_type__app_label=app, codename=grant))
    c = client(actor)
    nav = c.get(DIRECTORY).data["navigation"]
    assert nav["links"] == {"Academic review": "/platform/english-reviews"}
    assert {k for k, v in nav["reviews"].items() if v} == expected
    for name, allowed in (("offers", "offers" in expected), ("forms", "offers" not in expected)):
        assert c.get(f"/api/v1/english/reviews/{name}/").status_code == (200 if allowed else 403)
    actor.user_permissions.clear()
    revoked = client(type(actor).objects.get(pk=actor.pk))
    assert not revoked.get(DIRECTORY).data["navigation"]["links"]
    assert revoked.get("/api/v1/english/reviews/forms/").status_code == 403
    assert revoked.get("/api/v1/english/reviews/offers/").status_code == 403
