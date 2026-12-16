import pytest
from django.utils import timezone
from apps.courses.models import CourseReview, Enrollment
from apps.courses.tests.factories import FreeCourseFactory, LessonFactory
from apps.users.tests.factories import UserFactory
from apps.profiles.education_models import EnglishResource, PracticeAttempt
from apps.profiles.test_trial_booking import client
from apps.profiles import english_study
from apps.profiles.test_teaching_calendar import calendar_offer_fixture  # noqa: F401
from apps.profiles.test_lesson_management import booked_lesson_fixture  # noqa: F401

pytestmark=pytest.mark.django_db
BASE="/api/v1/english/study/"


@pytest.fixture
def people(monkeypatch):
    monkeypatch.setattr(english_study.qa_timing,"model",lambda: None)
    return UserFactory(role="student"),UserFactory(role="student"),UserFactory(role="instructor")


def resource(author,**kw):
    fields=dict(title="Requests",category="grammar",objective="conversation",level="A2",author=author,
                reviewer=UserFactory(),approved_at=timezone.now(),definition=dict(kind="grammar",content={"questions":[
                dict(kind="blank",prompt="I __ ready.",expected=["am"],choices=[],explanation="Use am with I.",ignore_case=True,normalize_spaces=True),
                dict(kind="short",prompt="Write a request.",expected=[],choices=[],explanation="Use please.")] }))
    return EnglishResource.objects.create(**{**fields,**kw})


def test_catalogue_requires_independent_mapping_and_current_lms_review(people):
    a,_,t=people
    c=FreeCourseFactory(instructor=t)
    url=BASE+"courses/"
    assert not client(None).get(url).data["count"]
    r=resource(t,course=c)
    assert not client(a).get(url).data["count"]
    CourseReview.objects.create(course=c,status="approved",reviewer=a)
    assert client(a).get(url,{"level":"A2","objective":"conversation"}).data["count"]==1
    assert not client(a).get(url,{"level":"C2"}).data["count"]
    r.withdrawn=True;r.save()
    assert not client(a).get(url).data["count"]


def test_private_attempt_draft_scoring_retry_and_revocation(people):
    a,b,t=people
    r=resource(t)
    start=f"{BASE}practice/{r.pk}/start/"
    assert client(t).post(start).status_code==403
    e=client(a).post(start).data
    assert "expected" not in str(e) and "Use am" not in str(e)
    assert client(a).post(start).data["id"]==e["id"]
    dest=f"{BASE}attempts/{e['id']}/"
    assert client(b).get(dest).status_code==404
    draft={"version":1,"submit":False,"answers":["am"]}
    assert (e["objective"], e["category"]) == (r.objective, r.category)
    assert client(a).put(dest,draft,format="json").data["version"]==2
    assert client(a).get(BASE+"plan/").data["checkpoints"][0]["progress"] == "1 response saved"
    assert client(a).put(dest,draft,format="json").status_code==409
    done=client(a).put(dest,{"version":2,"submit":True,"answers":["AM","Please help."]},format="json").data
    assert not any(row["href"].endswith(str(e["id"])) for row in client(a).get(BASE+"plan/").data["checkpoints"])
    assert done["result"]["results"]==[True,None] and done["result"]["possible"]==1
    assert client(a).post(start).data["id"]!=e["id"]
    assert PracticeAttempt.objects.filter(learner=a).count()==2
    r.withdrawn=True;r.save()
    assert client(a).get(dest).status_code==404
    assert client(a).post(start).status_code==404


def test_plan_and_resume_recheck_entitlements(people):
    a,b,t=people
    r=resource(t)
    cp=f"{BASE}plan/"
    act={"action":"sequence","priorities":["grammar","speaking"]}
    assert client(a).post(cp,act,format="json").data["recommendations"][0]["id"]==r.pk
    assert client(b).get(cp).data["recommendations"]==[]
    e=client(a).post(f"{BASE}practice/{r.pk}/start/").data
    assert client(a).get(cp).data["checkpoints"][0]["href"].endswith(str(e["id"]))
    assert not client(b).get(cp).data["checkpoints"]
    c=FreeCourseFactory(instructor=t);resource(t,course=c)
    CourseReview.objects.create(course=c,status="approved",reviewer=b)
    lesson=LessonFactory(course=c)
    enrollment=Enrollment.objects.create(course=c,user=a)
    assert any(str(lesson.pk) in x["href"] for x in client(a).get(cp).data["checkpoints"])
    enrollment.status="completed";enrollment.save()
    assert all(str(lesson.pk) not in x["href"] for x in client(a).get(cp).data["checkpoints"])
    assert client(b).post(cp,{"action":"revision","kind":"words","booking":str(r.pk)},format="json").status_code==404



def test_plan_published_source_and_repeat_revision(setup, monkeypatch):
    from uuid import uuid4
    from apps.profiles.education_models import StudySequence
    from apps.profiles.postlesson_models import LessonReportVersion
    monkeypatch.setattr(english_study.qa_timing, "model", lambda: None)
    booking, learner, teacher, _ = setup
    url = BASE + "plan/"
    source = LessonReportVersion.objects.create(booking=booking, author=teacher, sequence=1,
        request_id=uuid4(), published=True, content={"topic": "Requests", "words": [{"word": "please"}]})
    LessonReportVersion.objects.create(booking=booking, author=teacher, sequence=2, request_id=uuid4(),
        content={"topic": "Private draft"})
    advice = client(learner).get(url).data["teacher_advice"]
    assert len(advice) == 1
    assert (advice[0]["teacher"], advice[0]["published_at"], advice[0]["title"]) == (
        booking.teacher_name, source.created_at, "Requests")
    assert not client(UserFactory(role="student")).get(url).data["teacher_advice"]
    data = {"action": "revision", "kind": "words", "booking": str(booking.pk)}
    assert client(learner).post(url, data, format="json").status_code == 200
    first = StudySequence.objects.get(learner=learner)
    assert client(learner).post(url, data, format="json").status_code == 200
    assert StudySequence.objects.get(learner=learner).revision_at == first.revision_at


def test_relationship_reviews_preserve_evidence_and_public_privacy(setup, monkeypatch):
    from apps.profiles.classroom_models import LessonFinding
    from apps.profiles.education_models import RatingEvent, TeacherRating
    from django.contrib.auth.models import Permission
    monkeypatch.setattr(english_study.qa_timing,"model",lambda:None)
    b,a,t,offer=setup
    outsider=UserFactory()
    staff=UserFactory(is_staff=True)
    staff.user_permissions.add(Permission.objects.get(codename="moderate_teacher_rating"))
    review=BASE+"reviews/booking/"+str(b.pk)+"/"
    public=f"/api/v1/english/teachers/{offer.pk}/reviews/"
    d={"stars":3,"comment":"Useful examples.","version":0}
    assert client(a).put(review,d,format="json").status_code==404
    b.status="completed";b.save()
    assert client(a).put(review,d,format="json").status_code==404
    LessonFinding.objects.create(booking=b,scheduled_start=b.start,closed_at=timezone.now(),policy_percent=70,
                                 original_seconds=1300,outcome="attended")
    assert client(outsider).put(review,d,format="json").status_code==404
    assert client(t).put(review,d,format="json").status_code==403
    r=client(a).put(review,d,format="json")
    assert r.status_code==200,r.data
    pk=r.data["id"]; endpoint=BASE+"reviews/"+str(pk)+"/"
    def action(u,kind,v,text):
        return client(u).post(endpoint,{"version":v,"action":kind,"text":text},format="json")
    assert client(a).put(review,d,format="json").status_code==409
    assert not client(None).get(public).data["count"]
    assert action(t,"publish",1,"Private").status_code==403
    assert action(staff,"publish",1,"Private moderation reason").status_code==200
    assert action(t,"respond",2,"Thank you").status_code==200
    assert client(a).get(BASE+"reviews/").data["reviews"][0]["response"]==""
    assert client(None).get(public).data["results"][0]["response"]==""
    assert action(staff,"publish_reply",3,"Approved reply").status_code==200
    item=client(None).get(public).data["results"][0]
    assert set(item)=={"id","stars","comment","date","response","verified"} and item["response"]=="Thank you"
    assert action(outsider,"report",4,"Private incident").status_code==200
    assert action(t,"appeal",4,"Private appeal").status_code==200
    assert client(None).get(public).data["count"]==1
    assert client(t).get(BASE+"reviews/moderation/").status_code==403
    rated=client(None).get(f"/api/v1/english/teachers/{offer.pk}/",{"ratings":1}).data
    assert rated["rating"]=={"count":1,"average":3}
    plain=client(None).get("/api/v1/english/teachers/").data["results"]
    assert all("rating" not in card for card in plain)
    enriched=client(None).get("/api/v1/english/teachers/",HTTP_ACCEPT="application/json;ratings=1").data["results"]
    assert next(c["rating"] for c in enriched if c["id"]==str(offer.pk))==rated["rating"]
    assert action(staff,"hide",4,"Private decision").status_code==200
    assert not client(None).get(public).data["count"]
    assert client(a).put(review,{**d,"stars":4,"version":5},format="json").status_code==200
    assert TeacherRating.objects.count()==1 and RatingEvent.objects.filter(kind="write").count()==2
    assert action(staff,"publish",6,"Reviewed update").status_code==200
    TeacherRating.objects.update(local_qa=True)
    assert not client(None).get(public).data["count"]
    TeacherRating.objects.update(local_qa=False)
    b.status="cancelled";b.save()
    assert not client(None).get(public).data["count"]
