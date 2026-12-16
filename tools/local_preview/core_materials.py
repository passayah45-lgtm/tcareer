"""Only the isolated core preview. No rights or records in a shared environment."""
from collections import defaultdict
from pathlib import Path
import secrets
from uuid import uuid4

from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.test import APIClient
from apps.profiles.education_models import AcademicItem, ProfessionalCategory, StudySequence
from apps.profiles.models import LanguageTeachingOffer
from apps.profiles.teaching_calendar import replace_rules
from apps.users.models import User
from apps.users.staff_models import StaffAppointment, StaffIdentityDecision
from qa_clock.pilot_pack import MODULES, SUPPLEMENTS
from package_demo.services import local_only

ROOT = "/api/v1/english/"
DESK = "study/academic/desk/"


@transaction.atomic
def seed_materials(home):
    local_only()
    if connection.settings_dict["NAME"] != "core_learning_1214" or home != Path("D:/T-Career-Development/core-1214"):
        raise RuntimeError("Isolated core preview required")
    if AcademicItem.objects.exists() or User.objects.filter(email__endswith="@core.example.test").exists():
        raise RuntimeError("Existing material or users protected")
    call_command("initialize_professional_categories")
    issuer = User.objects.create_user("setup@core.example.test", role="internal", is_active=False)
    clients, keys = {}, {}
    for role in ("author", "reviewer", "publisher"):
        secret = secrets.token_urlsafe(28)
        account = User.objects.create_user(role+"@core.example.test", secret, role="internal",
            full_name="QA Academic "+role.title(), is_email_verified=True)
        StaffIdentityDecision.objects.create(holder=account, verifier=issuer, method="in_person",
            status="verified", local_qa=True, remarks="Isolated demonstration only. No real identity verified.")
        StaffAppointment.objects.create(holder=account, department_id="academic", issuer=issuer,
            role="academic_"+role, state="active", accepted_at=timezone.now())
        clients[role]=APIClient()
        clients[role].force_authenticate(account)
        keys[role]=(account.email,secret)
    learner=User.objects.get(email="alex@packages.example.test")
    clients["learner"]=APIClient()
    clients["learner"].force_authenticate(learner)
    offer=LanguageTeachingOffer.objects.get(language_id="en")
    replace_rules(actor=offer.instructor.user,instructor_id=offer.instructor_id,expected_revision=0,zone="UTC",
        weekly={day:[(540,660)] for day in range(7)},overrides={},active=True)

    def post(actor,path,fields):
        reply=clients[actor].post(ROOT+path,fields,format="json")
        if reply.status_code not in (200,201):
            raise RuntimeError((actor,path,reply.status_code,str(reply.data)[:250]))
        return reply.data

    def publish(kind,title,level,skills,objective,**extra):
        content=dict(title="QA: "+title,level=level,skills=skills,pathway="general",objective=objective,
            source="T-Career local pilot; any audio uses offline Windows synthetic speech.",
            licence="Isolated QA only. Not cleared for distribution.",
            description="Sample exercise, not a validated proficiency result.",**extra)
        item=post("author",DESK,dict(kind=kind,content=content))
        for role, action in (("author","submit"),("reviewer","approve"),("publisher","publish")):
            item=post(role,DESK+str(item["id"])+"/",dict(action=action,token=item["token"]))
        return AcademicItem.objects.get(pk=item["id"]).live

    units=defaultdict(list)
    domains=defaultdict(list)
    def attach(release):
        d=release.content
        domains[d["level"]].extend(d["skills"])
        units[d["level"]].append(dict(title=d["title"], objective=d["objective"],resources=[str(release.practice_id)]))

    for m in MODULES+SUPPLEMENTS:
        detail=dict(m.extra)
        if m.skill in ("speaking","writing"):
            detail["professional_categories"]=[str(ProfessionalCategory.objects.get(seed_key="business-english").pk)]
        release=publish("resource",m.title,m.level,[m.skill],m.objective,
            definition=dict(kind=m.kind,title=m.title,instructions=m.instructions,content=m.content),**detail)
        attach(release)

    listening=publish("resource","A change of meeting time","A2",["listening"],"Identify two changed deadlines.",
        audio="team-briefing", transcript="The team meeting has moved from Tuesday to Thursday. Please send your weekly report before noon on Wednesday.",
        definition=dict(title="Meeting update",kind="grammar",instructions="Listen to the synthetic announcement. Write just the missing day.",
            content=dict(questions=[
                dict(kind="blank",prompt="The new meeting day is __.",expected=["Thursday"],explanation="The meeting moved from Tuesday to Thursday."),
                dict(kind="blank",prompt="The report is due before noon on __.",expected=["Wednesday"],explanation="The report is due the day before the meeting.")])) )
    attach(listening)
    career = publish("resource","A short interview answer","B1",["speaking"],"Describe a project and its outcome.",
        professional_categories=[str(ProfessionalCategory.objects.get(seed_key="job-interview-english").pk)],
        definition=dict(title="Interview rehearsal",kind="speaking",instructions="Practise aloud, then reflect on the example you gave.",
            content=dict(topic="Tell me about a problem you solved at work.",expressions="My role was... / As a result...",
                duration_minutes=2,criteria="Explain the situation, your contribution and one result.")))
    attach(career)
    for level, modules in units.items():
        release=publish("curriculum",level+" everyday English",level,list(dict.fromkeys(domains[level])),
            "Communicate in everyday and professional settings.",audience="English learners",entry_level=level,
            completion="Complete each linked activity and review your responses. No qualification is issued.",modules=modules)
        if level=="A2":
            StudySequence.objects.create(learner=learner,priorities=["reading","listening"],sequence_at=timezone.now(),
                weekly_targets={"curriculum_edition":str(release.pk)})

    # Separate, non-login fixture principals exercise the existing diagnostic signoff.
    for role, grant in (("writer","add_placementform"),("checker","review_english_placement")):
        principal=User.objects.create_user(role+"@core.example.test",role="internal")
        principal.user_permissions.add(Permission.objects.get(content_type__app_label="assessments",codename=grant))
        clients[role]=APIClient()
        clients[role].force_authenticate(principal)
    questions=[
        ("grammar","She __ to work every day.",["go","goes"],1),
        ("vocabulary","Which word means 'begin'?",["start","leave"],0),
        ("reading","The library closes at six. Can I visit at seven that evening?",["Yes","No"],1)]
    form=post("writer","reviews/forms/",dict(version="qa-sample-only",
        items=[dict(id=k,skill=k,prompt="QA sample: "+text,options=options,key=key) for k,text,options,key in questions],
        bands=[dict(minimum=0,level="A1"),dict(minimum=3,level="A2")]))
    post("checker","reviews/forms/"+str(form["id"])+"/",dict(answer_key_approved=True,revision=form["revision"]))
    attempt=post("learner","placement/attempts/",{"operation_key":str(uuid4())})
    post("learner","placement/attempts/"+str(attempt["id"])+"/submit/",{"responses":{k:key for k,_,_,key in questions}})
    for role, pair in keys.items():
        with (home/"private"/(role+".txt")).open("x",encoding="utf-8") as out:
            out.write("\n".join(pair)+"\n")
    print("Local sample counts:", {level:len(items) for level,items in units.items()})


@transaction.atomic
def examples(home):
    import json
    from apps.profiles.booking_models import TrialBooking
    from apps.profiles.postlesson_models import LessonReportVersion
    from apps.profiles.education_models import EnglishResource, PracticeAttempt
    from apps.profiles.study_attempt_policy import assessed_limit
    local_only()
    if connection.settings_dict["NAME"]!="core_learning_1214" or home!=Path("D:/T-Career-Development/core-1214"):
        raise RuntimeError("Only the dedicated W preview")
    booking=TrialBooking.objects.get(pk=json.loads((home/"fixture.json").read_text())["trial"],
        learner__email="alex@packages.example.test",instructor__user__email="morgan@packages.example.test")
    activity=EnglishResource.objects.filter(level="A2",category="writing",withdrawn=False).order_by("title").first()
    if (not activity or assessed_limit(activity) or LessonReportVersion.objects.filter(booking=booking).exists()
            or PracticeAttempt.objects.filter(learner=booking.learner,resource=activity).exists()):
        raise RuntimeError("No overwrite or assessed attempts permitted")
    def post(user, path, body):
        session=APIClient()
        session.force_authenticate(user)
        reply=session.post(ROOT+path,body,format="json")
        if reply.status_code not in (200,201):
            raise RuntimeError((path,reply.status_code,list(reply.data)))
        return reply.data
    data=post(booking.instructor.user,"lessons/"+str(booking.pk)+"/feedback/",dict(previous=None,action="publish",
        content={"topic":"QA sample: professional communication","summary":"Your message states the purpose clearly. Add a deadline and a polite closing."},
        request_id=str(uuid4())))
    opened=post(booking.learner,"study/practice/"+str(activity.pk)+"/start/",{})
    learner=APIClient()
    learner.force_authenticate(booking.learner)
    result=learner.put(ROOT+"study/attempts/"+str(opened["id"])+"/",
        dict(version=opened["version"],answers=["QA example: Could we meet on Thursday to review the report? Thank you."],submit=True),
        format="json")
    if result.status_code!=200 or result.data["result"]["possible"]!=0:
        raise RuntimeError("Expected ungraded writing")
    print("Synthetic feedback published, one ungraded writing submission.",bool(data))
