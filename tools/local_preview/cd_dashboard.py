"""Loopback-only CD acceptance fixture, never reuse or replace an existing database."""
import os
import secrets
import sys
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import learning_gate as seed
import portable_role_gate as qa

CORE = os.environ.get("TCAREER_CORE_PREVIEW") == "1"
DB = "core_learning_1214" if CORE else "cd1_learner_1214"
HOME = qa.BASE.parent / ("core-1214" if CORE else "cd1-1214")


def configure():
    qa.check()
    qa.configure("common")
    os.environ.update(TCAREER_CD1_PREVIEW="1", DJANGO_SETTINGS_MODULE="l10_demo_settings",
                      DATABASE_URL=os.environ["DATABASE_URL"].rsplit("/", 1)[0]+"/"+DB)
    import django
    django.setup()
    from django.db import connection
    from package_demo.services import local_only
    local_only()
    if connection.settings_dict["NAME"] != DB:
        raise RuntimeError("Expected isolated CD database")


def populate():
    from django.db import transaction
    from django.utils import timezone
    from apps.users.models import User, UserPrivacySettings
    from apps.ai_platform.models import AICareerGoal, AICareerRoadmap
    from apps.careers.models import Portfolio, PortfolioSkill, Resume, CareerResume
    from apps.courses.models import Course, Lesson, Enrollment, LessonProgress
    from apps.jobs.models import JobApplication, JobListing, Interview, SavedJob
    from apps.organizations.models import Organization
    from apps.profiles.booking_models import TrialBooking
    from apps.profiles.postlesson_models import LessonHomework
    from apps.profiles.models import LearnerLanguageProfile
    from package_demo import services, subscriptions, fixture

    with transaction.atomic():
        (HOME/"private").mkdir(parents=True,exist_ok=False)
        fixture.seed(HOME)
        other = secrets.token_urlsafe(27)
        User.objects.create_user("sam@cd.example.test",other,role="student",full_name="Sam West",
                                 timezone="Africa/Conakry",is_email_verified=True)
        with (HOME/"private"/"new-learner.txt").open("x") as file:
            file.write(other)
        user = User.objects.get(email="alex@packages.example.test")
        user.full_name = "Alex Morgan"
        user.timezone = "Asia/Kolkata"
        user.is_public_profile = True
        user.save(update_fields=["full_name","timezone","is_public_profile"])
        UserPrivacySettings.objects.create(user=user, public_profile=True, open_to_work=False)
        LearnerLanguageProfile.objects.filter(user=user).update(timezone=user.timezone)
        trial = TrialBooking.objects.get(learner=user)
        teacher = trial.instructor.user
        rev = services.configure(teacher,trial.offer_id,dict(previous=1,unit=Decimal("14"),minutes=45,
                                 quantities=[1,4,8,12],monthly=[4,8,12]))
        services.publish(services.Revision.objects.get(number=1,offer=trial.offer).publication.reviewer,trial.offer_id,2)
        agreement = subscriptions.start(user,trial.offer_id,rev.number,8,False,uuid4())
        subscriptions.decide(agreement.pk,1,uuid4(),True)
        now = timezone.now().replace(second=0,microsecond=0)
        start = now+timedelta(days=1)
        TrialBooking.objects.create(learner=user,offer=trial.offer,instructor=trial.instructor,teacher_name=trial.teacher_name,
            start=start,end=start+timedelta(minutes=30),teacher_timezone="UTC",learner_timezone=user.timezone,
            minutes=30,price=0,currency=trial.currency,offer_revision=trial.offer_revision)
        LessonHomework.objects.create(booking=trial,definition={"title":"Describe a trend in a chart","questions":[]},
            category="writing",guidance="Write two sentences comparing monthly sales.",submission_format="text",
            due=now+timedelta(hours=9),token=uuid4(),state="assigned")
        tutor = User.objects.create_user("tutor@cd.example.test",role="instructor",full_name="Nora Lane")
        for index,(name,lessons) in enumerate([
            ("SQL for data analysis",["Choosing columns", "Filtering rows", "Grouping results", "Joining tables"]),
            ("Data visualization",["Chart selection","Colour and contrast","Labelling axes"]),
        ]):
            course = Course.objects.create(instructor=tutor,title=name,description="A practical introduction to "+name,
                short_description="Work with a small sales dataset.",status="published",price=0,level="beginner")
            enrollment = Enrollment.objects.create(user=user, course=course,last_accessed_at=now-timedelta(days=index))
            for pos,title in enumerate(lessons,1):
                item = Lesson.objects.create(course=course,title=title,position=pos,is_published=True,lesson_type="text",
                    content=title+"\n\nConsider a table of monthly sales. Compare the totals for two regions and explain the difference.")
                if pos <= 2-index:
                    LessonProgress.objects.create(enrollment=enrollment,lesson=item,is_completed=True,completed_at=now)
        profile=Portfolio.objects.create(user=user,headline="Junior data analyst",desired_role="Data analyst",
                                         bio="I turn customer questions into reports.",profile_views=17)
        for skill in ["SQL","Python","Power BI","Tableau","Statistics","Excel","Presentation","Pandas","Research",
                      "Data quality","Data modelling","Visualization","Reporting","Business English","Forecasting"]:
            PortfolioSkill.objects.create(portfolio=profile,name=skill)
        Resume.objects.create(user=user,title="First CV")
        CareerResume.objects.create(user=user,title="Analyst resume",target_role="Data analyst",is_default=True,
                                   summary="I build data dashboards.",education=[{"institution":"Demo College","degree":"BSc"}])
        CareerResume.objects.create(user=user,title="Research resume")
        goal=AICareerGoal.objects.create(user=user,title="Become a data analyst",target_role="Data analyst",
                                          progress_percentage=40)
        AICareerRoadmap.objects.create(user=user,goal=goal,title="Data analysis foundations",progress_percentage=25)
        for i,company in enumerate(["Harbor Analytics","Northwind Labs","Fieldwork","Bright Retail","Signal Studio",
                                     "Keystone","Lighthouse","City Services","Peak Research","Cloudline","Summit","Willow"]):
            org=Organization.objects.create(name=company,organization_type="company")
            job=JobListing.objects.create(organization=org,title=["Data analyst","Reporting specialist","BI analyst"][i%3],
                company_name=company,description="Build monthly sales reports.",is_active=True,required_skills=["SQL","Excel"])
            if i<9:
                app=JobApplication.objects.create(candidate=user,organization=org,job=job,
                    stage="interview_scheduled" if i<7 else ("applied" if i==7 else "draft"))
                if i<7:
                    Interview.objects.create(organization=org,application=app,scheduled_start=now+timedelta(days=i,hours=3),
                                             interview_type="online")
            else:
                SavedJob.objects.create(user=user,job=job)


def measure():
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from rest_framework.test import APIClient
    from apps.users.models import User
    from time import perf_counter
    client=APIClient()
    client.force_authenticate(user=User.objects.get(email="alex@packages.example.test"))
    for _ in range(5):
        with CaptureQueriesContext(connection) as queries:
            start=perf_counter()
            result=client.get("/api/v1/jobs/student/dashboard/?summary_only=1")
            print("HTTP",result.status_code,"queries",len(queries),"milliseconds",round((perf_counter()-start)*1000),
                  "bytes",len(result.content))
    data=result.json()["data"]
    print({k:data.get(k) for k in ["skills_total","upcoming_interviews_total","resume_completion","applications_submitted"]},
          "previews",len(data["skills_summary"]),len(data["schedule"]["events"]),
          "stages",data["student_analytics"]["applications_by_status"],"open",data["career_goals"]["open_to_work"])


if __name__=="__main__":
    if not Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve().is_relative_to(qa.BASE.parent/"evidence"):
        raise RuntimeError("Use the development storage wrapper")
    action=sys.argv[1]
    if action=="preview":
        from certification_gate import preview
        ports = (3588,3589,8304) if CORE else (3586,3587,8303)
        preview(HOME,*ports,__file__)
    else:
        if action=="init":
            seed.create_database(DB)
        configure()
        from django.core.management import call_command
        if action=="init":
            call_command("migrate",interactive=False,verbosity=0)
            populate()
        elif action=="materials" and CORE:
            from core_materials import seed_materials
            seed_materials(HOME)
        elif action=="examples" and CORE:
            from core_materials import examples
            examples(HOME)
        elif action=="measure":
            measure()
        elif action=="serve":
            call_command("runserver","127.0.0.1:8304" if CORE else "127.0.0.1:8303",use_reloader=False,verbosity=0)
        elif action=="check":
            call_command("check")
            call_command("makemigrations",dry_run=True,check=True)
        else:
            raise ValueError(action)
