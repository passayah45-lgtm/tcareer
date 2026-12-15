from django.db import connection,transaction
from decimal import Decimal
from apps.profiles.models import InstructorProfile, LanguageTeachingOffer
from apps.users.models import User
from .models import Revision
from .services import configure,local_only,publish


@transaction.atomic
def prepare(pending_edit=False):
    local_only()
    if connection.settings_dict["NAME"]!="l10_checkout_ux":
        raise RuntimeError("Only the dedicated checkout acceptance database is permitted.")
    source=Revision.objects.get(actor__email="morgan@packages.example.test",number=2)
    if pending_edit:
        configure(source.actor,source.offer_id,dict(previous=2,unit=Decimal("5"),minutes=45,
            quantities=[1,4,8,12],monthly=[4,8,12,16]))
        return
    teacher=User.objects.create_user("riley@packages.example.test",role="instructor",full_name="Riley")
    profile,_=InstructorProfile.objects.update_or_create(user=teacher,defaults={"verification_status":"verified"})
    original=source.offer
    offer=LanguageTeachingOffer.objects.create(instructor=profile,language=original.language,currency=original.currency,
        display_name="Riley",biography="Synthetic conversation lessons.",qualifications="Demonstration profile.",
        experience_years=2,levels=["A2"],specializations=["general"],trial_minutes=30,price=0,timezone="UTC",
        opted_in=True,state="published",reviewer=original.reviewer,reviewed_at=original.reviewed_at)
    r=configure(teacher,offer.pk,dict(previous=0,unit=Decimal("13"),minutes=30,
        quantities=[1,4],monthly=[4,8,12,16]))
    publish(source.publication.reviewer,offer.pk,r.number)
