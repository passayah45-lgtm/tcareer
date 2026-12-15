import pytest
from django.core.management import call_command

from apps.audit.models import AuditLog
from apps.courses.models import CourseReview
from apps.courses.services import EnrollmentService, ProgressService
from apps.courses.tests.factories import PublishedCourseFactory, LessonFactory
from apps.profiles.education_models import AcademicRelease, ProfessionalCategory
from apps.profiles.test_academic_library import BASE, CONTENT, LIB, act, client, create, people, publish

pytestmark = pytest.mark.django_db
CAT = BASE + "professions/"
MANAGE = CAT + "manage/"


def test_initializer_preserves_existing_edits():
    old = ProfessionalCategory.objects.create(name="BUSINESS ENGLISH", position=1)
    call_command("initialize_professional_categories")
    old.refresh_from_db()
    assert old.seed_key == "business-english" and old.position == 1
    old.name, old.archived = "Business communication", True
    old.save()
    call_command("initialize_professional_categories")
    old.refresh_from_db()
    assert old.archived and ProfessionalCategory.objects.count() == 15


def test_manage_permissions_cycle_and_stale(people):
    a, r, p, learner = people
    for user, status in [(None, 401), (learner,403), (a,403), (r,403)]:
        assert client(user).post(MANAGE, {"name":"Private"}, format="json").status_code == status
    def write(data, pk=""):
        return client(p).post(MANAGE+(f"{pk}/" if pk else ""), data, format="json")
    parent = write({"name":"Engineering"}).data
    child = write({"name":"Land surveying","parent":parent["id"]}).data
    assert write({"name":"engineering"}).status_code == 400
    assert write({"name":"Engineering","version":1,"parent":child["id"]}, parent["id"]).status_code == 400
    assert write({"name":"Engineering","version":1,"archived":True},parent["id"]).status_code == 200
    assert write({"name":"Stale","version":1},parent["id"]).status_code == 409
    assert client(learner).get(CAT+str(parent["id"])+"/").status_code == 404
    assert AuditLog.objects.filter(action__startswith="professional_category.").count() == 3


def test_icons_are_configurable_and_only_safe_keys_are_accepted(people):
    a,r,p,learner=people
    call_command("initialize_professional_categories")
    public=client(None).get(CAT).data["categories"]
    assert next(x for x in public if x["name"]=="Aviation")["icon"]=="plane"
    row=client(p).post(MANAGE,{"name":"New profession"},format="json").data
    assert row["icon"]=="briefcase"
    url=MANAGE+str(row["id"])+"/"
    for icon in ["https://example.test/icon","<svg/>"]:
        assert client(p).post(url,{"name":"New profession","version":1,"icon":icon},format="json").status_code==400
    assert client(learner).post(url,{"name":"New profession","version":1,"icon":"plane"},format="json").status_code==403
    assert client(p).post(url,{"name":"New profession","version":1,"icon":"education"},format="json").data["version"]==2
    assert client(None).get(CAT+str(row["id"])+"/").data["category"]["icon"]=="education"


@pytest.mark.parametrize("name", ["Demo: Ocean survey", "Demo: Museum education"])
def test_profession_full_journey(people, name):
    a,r,p,learner=people
    subject=client(p).post(MANAGE,{"name":name,"industry":"Fieldwork"},format="json").data
    key=str(subject["id"])
    detail=CAT+key+"/"
    course=PublishedCourseFactory(title=name+" English",price=0)
    CourseReview.objects.create(course=course,status="approved",reviewer=r)
    lesson=LessonFactory(course=course,is_published=True,lesson_type="text")
    resource=publish(people,data={**CONTENT,"professional_categories":[key]})
    resource_id=client(learner).get(LIB+str(resource["id"])+"/").data["practice"]
    meta={k:CONTENT[k] for k in ("level","skills","pathway","objective","licence","source")}
    curriculum=create(a,"curriculum",{**meta,"title":name+" pathway","audience":"Adults","completion":"Finish practice",
        "professional_categories":[key],"professional_courses":[str(course.pk)],
        "modules":[{"title":"Field notes","objective":"Describe observations","resources":[str(resource_id)]}]})
    assert not client(learner).get(detail).data["courses"]
    sent=act(a,curriculum,"submit")
    act(a,sent,"approve",403)
    live=act(p,act(r,sent,"approve"),"publish")
    from apps.courses.models import Enrollment, LessonProgress
    from apps.users.staff_models import StaffAppointment
    base=f"/api/v1/courses/{course.pk}/"
    preview=base+"academic-preview/"
    before=(Enrollment.objects.count(),LessonProgress.objects.count())
    for staff in (a,r,p):
        assert client(staff).get(base+"participation/").data["can_preview"]
        response=client(staff).get(preview)
        assert response.status_code==200 and response.data["lessons"][0]["text"]==lesson.content
        assert set(response.data)=={"title","lessons"}
    assert client(learner).get(preview).status_code==403
    appointment=StaffAppointment.objects.get(holder=p)
    appointment.state="suspended";appointment.save()
    assert client(p).get(preview).status_code==403
    appointment.state="active";appointment.save()
    assert before==(Enrollment.objects.count(),LessonProgress.objects.count())
    assert live["history"][0]["actor_name"]==p.full_name
    assert client(learner).get(BASE+"academic/desk/"+str(live["id"])+"/").status_code in (403,404)
    res=client(learner).get(detail,{"industry":"Fieldwork","level":"A1"}).data
    assert len(res["courses"])==1 and res["courses"][0]["progress"] is None
    assert res["courses"][0]["level"]==course.get_level_display()
    assert res["category"]["course_count"]==1
    assert len(res["materials"])==2 and "Private guide" not in str(res)
    assert "actor_name" not in str(res)
    guest=client(None).get(detail).data
    assert guest["materials"]==[] and guest["courses"][0]["progress"] is None
    assert not client(learner).get(detail,{"level":"C2"}).data["courses"]
    enrolled=EnrollmentService.enroll(learner,course)
    assert any(c["href"]==f"/learn/{course.slug}/{lesson.pk}" for c in client(learner).get(BASE+"plan/").data["checkpoints"])
    ProgressService.mark_text_lesson_complete(enrolled,lesson)
    assert client(learner).get(detail).data["courses"][0]["progress"]["completed_lessons"]==1
    assert client(a).get(detail).data["courses"][0]["progress"] is None
    CourseReview.objects.create(course=course,status="rejected",reviewer=r)
    assert not client(learner).get(detail).data["courses"]
    result=client(p).post(MANAGE+key+"/",{"name":name,"archived":True,"version":1},format="json")
    assert result.status_code==200 and client(learner).get(detail).status_code==404
    assert AcademicRelease.objects.get(pk=live["releases"][0]["id"]).content["professional_courses"]==[str(course.pk)]
    assert enrolled.lesson_progress.filter(lesson=lesson,is_completed=True).exists()
    restored=client(p).post(MANAGE+key+"/",{"name":name,"archived":False,"version":2},format="json")
    assert restored.status_code==200
    assert client(learner).get(detail).data["category"]["course_count"]==0
    assert AcademicRelease.objects.get(pk=live["releases"][0]["id"]).content["modules"]==live["content"]["modules"]
