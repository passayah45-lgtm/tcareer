import json

import pytest
from rest_framework.test import APIClient

from apps.profiles.test_english_market import BASE, catalog  # noqa: F401
from apps.profiles.models import InstructorProfile
from apps.users.tests.factories import UserFactory


@pytest.mark.django_db
def test_review_and_publication_recheck_controller(settings, catalog):
    root = UserFactory(role="super_admin")
    admin = UserFactory(role="platform_admin")
    owner = UserFactory(role="instructor")
    InstructorProfile.objects.update_or_create(user=owner, defaults={"verification_status": "verified"})
    accounts = dict(super_admin=str(root.pk), platform_admin=str(admin.pk), instructor=str(owner.pk))
    settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps(accounts)
    teacher, reviewer = APIClient(), APIClient()
    teacher.force_authenticate(owner)
    reviewer.force_authenticate(admin)
    mine = BASE + "teaching-offer/"
    offer = teacher.put(mine, dict(
        display_name="Test Instructor", biography="Workplace English practice.",
        qualifications="Test training", experience_years=2, levels=["A2"],
        specializations=["business"], trial_minutes=30, price="0", currency="USD",
        timezone="UTC", opted_in=True), format="json")
    assert offer.status_code == 200
    path = BASE + f"reviews/offers/{offer.data['id']}/"
    decision = {"revision": 1, "decision": "approve"}
    assert reviewer.post(path, decision, format="json").status_code == 403
    separate = UserFactory(role="platform_admin")
    reviewer.force_authenticate(separate)
    assert reviewer.post(path, decision, format="json").status_code == 200
    token = {"edit_token": teacher.get(mine).data["edit_token"]}
    settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps(dict(accounts, platform_admin=str(separate.pk)))
    assert teacher.post(mine+"publish/", token, format="json").status_code == 409
    assert teacher.get(mine).data["application_status"] == "ready_to_publish"
    settings.FOUNDER_CONTROLLED_ACCOUNTS = json.dumps(accounts)
    assert teacher.post(mine+"publish/", token, format="json").status_code == 200
