"""Explicit local-only QA identities. No superuser creation, email or automatic seed."""
import json
import os
from pathlib import Path
import secrets

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from rest_framework.test import APIRequestFactory

from apps.users import governance
from apps.users.email_verification import EmailVerificationToken
from apps.users.models import User
from apps.users.staff_access import highest
from apps.users.views import verify_email


class Command(BaseCommand):
    help = "Prepare disposable staff acceptance accounts on the isolated classroom database only."

    def handle(self, **options):
        db = connection.settings_dict
        if (not settings.CLASSROOM_LOCAL or db["NAME"] != "tcareer_classroom_dev"
                or db["HOST"] != "127.0.0.1" or str(db["PORT"]) != "59880"):
            raise CommandError("Local classroom acceptance database required.")
        private = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Classroom-Private" / "governance"
        root_file = private / "qa-super-admin.json"
        root = User.objects.get(email="governance-root-qa@classroom.example.test")
        if not highest(root) or not root.check_password(json.loads(root_file.read_text(encoding="utf-8-sig"))["password"]):
            raise CommandError("Use the previously authorized local QA administrator.")
        roles = [
            ("director", "academic_director"), ("author", "academic_author"),
            ("reviewer", "academic_reviewer"), ("publisher", "academic_publisher"),
            ("teacher-author", "academic_author"), ("delegated-admin", "platform_administrator"),
            ("teacher", None), ("learner", None), ("candidate", None), ("teacher-candidate",None),
            ("recruiter",None), ("organization",None),
        ]
        for label, role in roles:
            email = f"governance-{label}-qa@classroom.example.test"
            file = private / f"{label}.json"
            # A repeat run must never restore a withdrawn appointment or reset a password.
            with transaction.atomic():
                with connection.cursor() as cur:
                    cur.execute("SELECT pg_advisory_xact_lock(%s)", [7942168])
                user = User.objects.filter(email=email).first()
                if user is not None:
                    if not file.is_file() or not user.check_password(json.loads(file.read_text())["password"]):
                        raise CommandError("Existing account not paired with its private QA credential.")
                else:
                    if file.exists():
                        raise CommandError("Unpaired QA credential; review it before continuing.")
                    password = secrets.token_urlsafe(36)
                    user = User.objects.create_user(email, password, full_name=f"QA {label.replace('-', ' ').title()}",
                        role="instructor" if label.startswith("teacher") else {"recruiter":"recruiter","organization":"company_admin"}.get(label,"student"))
                    if label=="organization":
                        from apps.organizations.models import Organization,OrganizationMembership
                        org=Organization.objects.create(name="Governance QA Company",organization_type="company",status="active",owner=user,created_by=user)
                        OrganizationMembership.objects.create(user=user,organization=org,role="company_admin")
                    proof = EmailVerificationToken.create_for_user(user)
                    response = verify_email(APIRequestFactory().post("/api/v1/auth/verify-email/", {"token": proof}, format="json"))
                    if response.status_code != 200:
                        raise CommandError("Local mailbox simulation failed.")
                    user.refresh_from_db()
                    if role or label in ("candidate","teacher-candidate"):
                        governance.attest(root,user.pk,"verified","qa_fixture","Local QA simulation only.")
                    if role:
                        # Fixture creation is not an independent approver or the recipient.
                        governance.invite(root,user.pk,"academic",role,"",[],reason="Local QA proposal")
                    with file.open("x",encoding="utf-8") as out:
                        json.dump({"email":email,"password":password},out)
        self.stdout.write(f"Checked {len(roles)} isolated QA accounts. New proposals need independent approval and acceptance.")
