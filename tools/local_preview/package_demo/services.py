from datetime import timedelta
import os

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.geo.lesson_currency import UNITS
from apps.profiles.english_offers import published
from apps.profiles.language_access import public_learning, require_offer_review
from apps.profiles.models import LanguageTeachingOffer as Offer
from apps.users.models import User
from common.english import require_role
from .models import Confirmation, Movement, Publication, Purchase, Revision


def local_only():
    db = connection.settings_dict
    if not (os.environ.get("DEPLOY_ENVIRONMENT","test").lower() in {"test","local","development"}
            and settings.SETTINGS_MODULE == "l10_demo_settings" and settings.DEPLOY_ENVIRONMENT == "test"
            and db["HOST"] == "127.0.0.1" and str(db["PORT"]) == "59880"
            and db["NAME"] in {"core_learning_1214","test_core_learning_1214","cd1_learner_1214","test_cd1_learner_1214","l10_checkout_ux","test_l10_checkout_ux","l10_package_demo","test_l10_package_demo","l10_package_review","test_l10_package_review"}):
        raise Http404


def available(o):
    public_learning(o.language_id)
    return published(o.language_id).filter(pk=o.pk,instructor_id=o.instructor_id).exists()


def current(o):
    r = Revision.objects.filter(offer=o).order_by("-number").first()
    return r if (r and r.offer_version==o.revision and r.language==o.language_id and r.currency==o.currency_id
                 and r.actor_id==o.instructor.user_id and hasattr(r,"publication") and available(o)) else None


@transaction.atomic
def configure(actor,offer_id,data):
    local_only()
    require_role(actor,"instructor")
    o = get_object_or_404(Offer.objects.select_for_update(of=("self",)),pk=offer_id,instructor__user=actor)
    if not available(o):
        raise PermissionDenied()
    old=Revision.objects.filter(offer=o).order_by("-number").first()
    if data["previous"] != (old.number if old else 0):
        raise ValidationError({"previous":"Configuration changed. Refresh and try again."})
    unit=data["unit"]
    if o.currency_id not in UNITS or unit.quantize(UNITS[o.currency_id])!=unit:
        raise ValidationError({"unit":"Enter an amount in the original currency's minor units."})
    return Revision.objects.create(offer=o,number=data["previous"]+1,offer_version=o.revision,
        teacher_name=o.display_name,language=o.language_id,currency=o.currency_id,unit=unit,
        minutes=data["minutes"],quantities=sorted(set(data["quantities"])),
        monthly=sorted(set(data.get("monthly", old.monthly if old else []))),
        validity_days=settings.L10_DEMO_VALIDITY_DAYS,actor=actor)


@transaction.atomic
def publish(actor,offer_id,number):
    local_only()
    if not actor.is_active:
        raise PermissionDenied()
    o=get_object_or_404(Offer.objects.select_for_update(of=("self",)),pk=offer_id)
    require_offer_review(actor,o.language_id)
    r=Revision.objects.filter(offer=o).order_by("-number").first()
    if o.instructor.user_id==actor.pk or not available(o):
        raise PermissionDenied()
    if not r or r.number!=number or r.offer_version!=o.revision:
        raise ValidationError("Configuration changed. Refresh before approval.")
    Publication.objects.get_or_create(version=r,defaults={"reviewer":actor})
    return r


@transaction.atomic
def quote(actor,offer_id,number,quantity,key):
    local_only()
    require_role(actor,"student")
    actor=get_object_or_404(User.objects.select_for_update(),pk=actor.pk,is_active=True,role="student")
    old=Purchase.objects.filter(learner=actor,request=key).select_related("version").first()
    if old:
        if old.source!='package' or (old.version.offer_id,old.version.number,old.quantity)!=(offer_id,number,quantity):
            raise ValidationError("This request already identifies a different quote.")
        return old
    o=get_object_or_404(Offer.objects.select_for_update(of=("self",)),pk=offer_id)
    r=current(o)
    if not r or r.number!=number or quantity not in r.quantities or o.instructor.user_id==actor.pk:
        raise ValidationError("This package is not currently offered.")
    return Purchase.objects.create(learner=actor,version=r,request=key,quantity=quantity,total=r.unit*quantity)


@transaction.atomic
def confirm_local(purchase_id,key,accepted):
    """Trusted fixture operator only: intentionally no HTTP interface."""
    local_only()
    p=get_object_or_404(Purchase.objects.select_for_update(),pk=purchase_id)
    if p.source!='package':
        raise ValidationError('Use the authorized cycle decision for subscription lessons.')
    return _confirm(p,key,accepted)


def _confirm(p,key,accepted):
    old=Confirmation.objects.filter(purchase=p).first()
    if old:
        if old.request!=key or old.accepted!=accepted:
            raise ValidationError("This demonstration purchase already has a decision.")
        return old
    o=Offer.objects.select_for_update().get(pk=p.version.offer_id)
    if Confirmation.objects.filter(request=key).exists():
        raise ValidationError("This synthetic decision reference is already in use.")
    if accepted and (not p.learner.is_active or p.learner.role!="student" or current(o)!=p.version):
        raise ValidationError("This quote is no longer available for confirmation.")
    c=Confirmation.objects.create(purchase=p,request=key,accepted=accepted)
    if accepted:
        Movement.objects.create(purchase=p,kind="allocation",units=p.quantity)
    return c


def balance(p):
    counts={r["kind"]:r["n"] for r in p.movements.values("kind").annotate(n=Sum("units"))}
    a,r,end,used=(counts.get(k,0) for k in ("allocation","reserve","release","consume"))
    return dict(allocated=a,available=a-r+end,reserved=r-end-used,consumed=used)


def terms(r):
    return dict(version=r.number,teacher=r.teacher_name,language=r.language,minutes=r.minutes,
        unit=str(r.unit),currency=r.currency,validity_days=r.validity_days,
        monthly=[{"quantity":q,"total":str(r.unit*q)} for q in r.monthly],
        options=[{"quantity":q,"total":str(r.unit*q)} for q in r.quantities])


def can_schedule(p):
    o=p.version.offer
    if o.language_id!=p.version.language or o.instructor.user_id!=p.version.actor_id:
        return False
    try:
        if not available(o):
            return False
    except Http404:
        return False
    last=o.demo_package_revisions.filter(publication__isnull=False).order_by("-number").first()
    return bool(last and (last.monthly if p.source=='cycle' else last.quantities))


def deadline(p,c):
    return p.cycle.ends if p.source=='cycle' else c.at+timedelta(days=p.version.validity_days)


def display_zone(p,actor):
    from apps.profiles.models import LearnerLanguageProfile,TeachingCalendar
    if actor.pk==p.learner_id:
        return LearnerLanguageProfile.objects.filter(user=actor,language_id=p.version.language).values_list("timezone",flat=True).first() or "UTC"
    return TeachingCalendar.objects.filter(instructor_id=p.version.offer.instructor_id).values_list("timezone",flat=True).first() or p.version.offer.timezone


def history(p):
    c=getattr(p,"confirmation",None)
    end=deadline(p,c) if c and c.accepted else None
    restriction=None
    if end:
        if not can_schedule(p):
            restriction="The teacher is no longer available for this language. Unused credits are retained for review."
        elif timezone.now()>=end:
            restriction="The demonstration validity period has ended. Unused credits are retained for review."
    buckets=balance(p)
    buckets["restricted"]=buckets["available"] if restriction else 0
    buckets["available"]-=buckets["restricted"]
    return dict(reference=p.pk,zone=display_zone(p,p.learner),decision_at=c.at if c else None,synthetic=True,status="quoted" if not c else "confirmed" if c.accepted else "failed",
        created=p.created,confirmed_at=c.at if c and c.accepted else None,
        valid_until=end,source=p.source,restriction=restriction,
        quantity=p.quantity,total=str(p.total),terms=terms(p.version),balance=buckets)


def dashboard_summary(user, now):
    """Local-only preview of accepted allocations; never infer credit from a quote."""
    local_only()
    require_role(user, "student")
    from .models import LearningAgreement
    from apps.jobs.dashboard import zone
    from apps.profiles.models import LearnerLanguageProfile
    orders = Purchase.objects.filter(learner=user, confirmation__accepted=True).select_related(
        "learner", "version__offer__instructor", "confirmation", "cycle").order_by("-created", "pk")
    plans = LearningAgreement.objects.filter(learner=user, abandonment__isnull=True)
    current = plans.filter(cycles__begins__lte=now, cycles__ends__gt=now,
                           cycles__purchase__confirmation__accepted=True).distinct()
    def preview(order):
        record = history(order)
        return dict(source=order.source, teacher=order.version.teacher_name, language=order.version.language,
                    balance=record["balance"], valid_until=record["valid_until"], zone=zone(record["zone"]))
    packages = orders.filter(source="package")
    cycles = orders.filter(source="cycle",cycle__agreement__in=current,
                           cycle__begins__lte=now,cycle__ends__gt=now)
    summary = dict(synthetic=True, active=current.count(), agreements=plans.count(), packages=packages.count(),
                   items=[preview(order) for group in (cycles, packages) for order in group[:2]])
    future = Movement.objects.filter(kind="reserve",purchase__in=orders,schedule__learner=user,
        schedule__kind="regular_demo",schedule__status="confirmed",schedule__finishes__gt=now
    ).select_related("schedule","purchase__version").order_by("schedule__begins","pk")
    zones = dict(LearnerLanguageProfile.objects.filter(user=user).values_list("language_id","timezone"))
    events = [dict(kind="lesson",id=m.schedule_id,synthetic=True,at=m.schedule.begins,end=m.schedule.finishes,
                   zone=zone(zones.get(m.purchase.version.language)),title=m.purchase.version.teacher_name,
                   href="/language-learning/subscriptions" if m.purchase.source=="cycle" else "/language-learning/packages")
              for m in future[:8]]
    return summary, events, future.count()
