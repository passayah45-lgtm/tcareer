"""Explicit local-only acceptance database; never connects to the personal database."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from urllib.parse import quote

INDEPENDENT = os.environ.get("TCAREER_INDEPENDENT_REVIEW_QA") == "1"
PHASE2 = INDEPENDENT or os.environ.get("TCAREER_PHASE2_PREVIEW") == "1"
DB = "tcareer_independent_review_qa" if INDEPENDENT else "tcareer_role_integrity_phase2_qa" if PHASE2 else "tcareer_role_security_qa"
root = Path(__file__).resolve().parents[2]
private = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Classroom-Private" / (
    "independent-review-qa" if INDEPENDENT else "role-integrity-phase2" if PHASE2 else "role-security-acceptance"
)


def main(action):
    import psycopg2
    if INDEPENDENT and not private.is_dir():
        raise SystemExit("Provision an owner-restricted private QA directory before preparing independent review.")
    container = json.loads(subprocess.check_output(["docker", "inspect", "tcareer-english-s2-qa"]))[0]
    if container["NetworkSettings"]["Ports"]["5432/tcp"] != [{"HostIp":"127.0.0.1","HostPort":"59880"}]:
        raise SystemExit("Unexpected local PostgreSQL listener")
    config = dict(value.split("=", 1) for value in container["Config"]["Env"])
    connect = dict(user=config.get("POSTGRES_USER","postgres"), password=config["POSTGRES_PASSWORD"],host="127.0.0.1",port=59880)
    if action == "prepare":
        conn = psycopg2.connect(dbname="postgres", **connect)
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", [DB])
            if not cur.fetchone():
                from psycopg2 import sql
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DB)))
        conn.close()
        private.mkdir(parents=True, exist_ok=True)
        if not (private/"django.key").exists():
            with (private/"django.key").open("x") as f:
                f.write(secrets.token_urlsafe(50))
    os.environ.update(DATABASE_URL=f"postgresql://{quote(connect['user'],safe='')}:{quote(connect['password'],safe='')}@127.0.0.1:59880/{DB}",
        DJANGO_SETTINGS_MODULE="config.settings.test",SECRET_KEY=(private/"django.key").read_text(),
        ALLOWED_HOSTS="localhost,127.0.0.1", GOOGLE_OAUTH_CLIENT_ID="disabled",GOOGLE_OAUTH_CLIENT_SECRET="disabled")
    sys.path[:0] = [str(root/"backend"),str(root/"tools/classroom")]
    import django
    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connection,transaction
    assert connection.settings_dict["NAME"] == DB and connection.settings_dict["HOST"] == "127.0.0.1"
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
    workspace = INDEPENDENT and os.environ.get("TCAREER_REVIEW_WORKSPACE") == "1"
    port = 3526 if workspace else 3524 if INDEPENDENT else 3522 if PHASE2 else 3520
    settings.CSRF_TRUSTED_ORIGINS = [f"http://localhost:{port}", f"http://127.0.0.1:{port}"]
    if action == "fixture-ids" and PHASE2:
        from apps.organizations.models import Organization
        from apps.courses.models import Course, AcademicReviewerProfile
        from apps.assessments.models import QuizAttempt, QuizQuestion
        from apps.users.models import User
        course = Course.objects.get(slug="demo-delivery-updates-english")
        print(json.dumps({"course":str(course.pk), "lesson":str(course.lessons.filter(is_published=True).first().pk),
            "question":str(QuizQuestion.objects.get(course=course,position=1).pk),
            "reviewer":str(AcademicReviewerProfile.objects.get(user__email="reviewer-phase2@classroom.example.test").user_id),
            "org":str(Organization.objects.get(name="Demo Phase 2 Recruiting").pk),
            "grade":str(QuizAttempt.objects.get(enrollment__user__email="learner-qa@classroom.example.test",enrollment__course=course,attempt_number=1).pk)}))
        return
    if action == "serve":
        if workspace and os.environ.get("TCAREER_CATALOGUE_QA") == "1":
            return call_command("runserver","127.0.0.1:8263",use_reloader=False)
        return call_command("runserver","127.0.0.1:8262" if workspace else "127.0.0.1:8261" if INDEPENDENT else "127.0.0.1:8260" if PHASE2 else "127.0.0.1:8259",use_reloader=False)
    if action == "verify-independent" and INDEPENDENT:
        from apps.users.models import User
        from apps.users.staff_models import StaffAppointment
        from apps.courses.models import ReviewAssignment
        from common.permission_service import PermissionService
        accounts=User.objects.filter(role="internal")
        expected={"lead-phase2":"lead_reviewer","reviewer-phase2":"course_reviewer"}
        assert accounts.count()==len(expected)
        for alias,role in expected.items():
            user=accounts.get(email=alias+"@classroom.example.test")
            assert user.is_active and not user.is_staff and not user.is_superuser
            assert not hasattr(user,"instructor_profile") and not user.get_all_permissions()
            assert not PermissionService.can_participate_as_learner(user) and not user.enrollments.exists()
            print(alias,"primary:",user.role,"groups:",user.groups.count(),"memberships:",user.organization_memberships.count(),
                  "staff appointments:",StaffAppointment.objects.filter(holder=user).count())
            profile=user.academic_reviewer_profile
            assert profile.is_active and profile.reviewer_role==role
            print(alias,role,"verified; assigned items:",ReviewAssignment.objects.filter(assigned_reviewer=user).count())
        return
    if action == "check":
        from django.db.migrations.executor import MigrationExecutor
        executor = MigrationExecutor(connection)
        if executor.migration_plan(executor.loader.graph.leaf_nodes()):
            raise SystemExit("Pending acceptance migrations")
        call_command("check")
        call_command("makemigrations",check=True,dry_run=True)
        print("No pending migrations in the dedicated acceptance database.")
        return
    if action == "test":
        os.chdir(root/"backend")
        raise SystemExit(subprocess.call([sys.executable,"-m","pytest","--ds=config.settings.test",*sys.argv[2:]]))
    if action != "prepare":
        raise SystemExit("Expected prepare or serve")
    call_command("migrate",interactive=False,verbosity=0)
    from apps.users.models import User
    from apps.users.staff_models import StaffDepartment,StaffAppointment
    from apps.geo.models import Language
    from django.contrib.auth.models import Permission
    from qa_clock.management.commands.prepare_career_english import Command
    from apps.profiles.academics import PERMISSIONS
    with transaction.atomic():
        dept,_=StaffDepartment.objects.get_or_create(code="academic",defaults={"name":"Academic"})
        Language.objects.update_or_create(code="en",defaults={"is_content_language":True,"is_active":True})
        review_class = "internal" if INDEPENDENT else "instructor"
        extra = [("recruiter-phase2","recruiter",None),("lead-phase2",review_class,None),
                 ("reviewer-phase2",review_class,None),("records-phase2","student",None)] if PHASE2 else []
        for alias,role,editor in extra + [
            ("instructor-qa-moveeducation","instructor",None),("academic-author-qa","content_moderator","author"),
            ("academic-review-qa","content_moderator","review"),("academic-publish-qa","content_moderator","publish"),
            ("learner-qa","student",None),("assessment-qa","student",None),("dual-qa","instructor",None)]:
            email=alias+"@classroom.example.test"
            path=private/(alias+".txt")
            if not path.exists():
                with path.open("x") as out:
                    out.write(email+"\n"+secrets.token_urlsafe(32)+"\n")
            if User.objects.filter(email=email).exists():
                continue
            user=User.objects.create_user(email=email,password=path.read_text().splitlines()[1],role=role,
                full_name="Demo "+alias.split("-")[0].title(),is_staff=bool(editor),is_email_verified=True)
            if editor:
                user.user_permissions.add(Permission.objects.get(content_type__app_label="profiles",codename=PERMISSIONS[editor].split(".")[1]))
                StaffAppointment.objects.create(holder=user,department=dept,role={"author":"academic_author","review":"academic_reviewer","publish":"academic_publisher"}[editor],state="active",source="legacy")
            if alias=="dual-qa":
                user.user_permissions.add(Permission.objects.get(content_type__app_label="courses",codename="participate_as_learner"))
        call_command("initialize_professional_categories",verbosity=0)
        Command().prepare_examples()
        from apps.assessments.models import QuizQuestion
        from apps.courses.models import Course
        course=Course.objects.get(slug="demo-delivery-updates-english")
        QuizQuestion.objects.get_or_create(course=course, position=1,defaults={
            "question_text":"Demo: Which phrase describes an expected delivery time?",
            "options":["Estimated arrival","Shipping label","Package size","Street name"],
            "correct_index":0,"explanation":"Estimated arrival tells you when a delivery is expected.",
            "is_certificate_eligible":True,"review_status":"approved"})
        if PHASE2:
            from apps.organizations.models import Organization, OrganizationMembership, OrganizationRecruiterEntitlement
            from apps.courses.models import AcademicReviewerProfile, ReviewAssignment, Enrollment
            from apps.assessments.models import QuizAttempt
            from django.contrib.auth.models import Permission
            account = lambda alias: User.objects.get(email=alias+"@classroom.example.test")
            org, _ = Organization.objects.get_or_create(name="Demo Phase 2 Recruiting", defaults={"organization_type":"company"})
            OrganizationMembership.objects.get_or_create(user=account("recruiter-phase2"), organization=org, defaults={"role":"recruiter"})
            OrganizationRecruiterEntitlement.objects.get_or_create(organization=org, defaults={"can_post_jobs":True,"can_search_candidates":True,"max_recruiter_seats":1})
            lead, reviewer = account("lead-phase2"), account("reviewer-phase2")
            if INDEPENDENT:
                for person in (lead, reviewer):
                    if person.role != "internal" or person.is_staff or person.is_superuser or person.get_all_permissions():
                        raise SystemExit("Unexpected authority in independent QA fixture; no grants changed.")
            for person, role in [(lead,"lead_reviewer"),(reviewer,"course_reviewer")]:
                AcademicReviewerProfile.objects.get_or_create(user=person,defaults={"reviewer_role":role})
            item = QuizQuestion.objects.get(course=course,position=1)
            ReviewAssignment.objects.get_or_create(target_type="assessment", target_id=item.pk, assigned_reviewer=reviewer,
                defaults={"course":course,"assigned_by":lead})
            clerk = account("records-phase2")
            clerk.is_staff = True
            clerk.save(update_fields=["is_staff"])
            clerk.user_permissions.add(Permission.objects.get(content_type__app_label="assessments",codename="view_quizattempt"))
            enrollment, _ = Enrollment.objects.get_or_create(user=account("learner-qa"),course=course,defaults={"status":"completed"})
            QuizAttempt.objects.get_or_create(enrollment=enrollment,attempt_number=1,
                defaults={"answers":{},"score":0,"total_questions":1,"percentage":0,"passed":False})
    print("Isolated role acceptance ready. Credentials directory:",private)


if __name__ == "__main__":
    main(sys.argv[1])
