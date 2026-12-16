"""Local-only subscription lifecycle. Each month uses a separate Phase B credit lot."""
from calendar import monthrange
from uuid import NAMESPACE_URL, uuid4, uuid5
from django.db import IntegrityError,transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from . import services as svc
from .models import CheckoutAbandonment,CheckoutReceipt,LearningAgreement, LessonCycle, PlanInstruction, Purchase


def boundary(anchor,n):
    year,m=divmod(anchor.year*12+anchor.month-1+n,12)
    return anchor.replace(year=year,month=m+1,day=min(anchor.day,monthrange(year,m+1)[1]))


def owner(actor):
    svc.local_only()
    svc.require_role(actor,"student")
    return get_object_or_404(svc.User.objects.select_for_update(no_key=True),pk=actor.pk,is_active=True,role="student")


def approved(o,actor,version,quantity):
    r=svc.current(o)
    if not r or r.number!=version or quantity not in r.monthly or o.instructor.user_id==actor.pk:
        raise ValidationError("These monthly terms are not available. Review the current offer.")
    return r


def same_mandate(a,r):
    initial=a.instructions.select_related("version").earliest("pk").version
    return (r.offer_id,r.actor_id,r.language)==(initial.offer_id,initial.actor_id,initial.language)


def cycle(a,i,n):
    p=Purchase.objects.create(source="cycle",learner=a.learner,version=i.version,quantity=i.quantity,
        total=i.version.unit*i.quantity,request=uuid4())
    return LessonCycle.objects.create(agreement=a,number=n,instruction=i,purchase=p,
        begins=boundary(a.created,n-1),ends=boundary(a.created,n))


@transaction.atomic
def start(actor,offer,version,quantity,renew,request):
    actor=owner(actor)
    request=uuid5(NAMESPACE_URL,f'l10/start/{actor.pk}/{request}')
    a=LearningAgreement.objects.filter(learner=actor,request=request).first()
    if not a:
        a=LearningAgreement.objects.filter(learner=actor,checkoutreceipt__request=request).first()
    if a:
        i=a.instructions.earliest("pk")
        if (a.offer_id,i.version.number,i.quantity,i.renew)!=(offer,version,quantity,renew):
            raise ValidationError("This request identifies different terms.")
        return a
    o=get_object_or_404(svc.Offer.objects.select_for_update(of=("self",)),pk=offer)
    now=timezone.now()
    active=LessonCycle.objects.filter(agreement__learner=actor,agreement__offer=o,
        purchase__version__actor_id=o.instructor.user_id,purchase__version__language=o.language_id,
        purchase__confirmation__accepted=True,begins__lte=now,ends__gt=now).order_by("begins","pk").first()
    if active:
        raise ValidationError({"detail":"You already have a funded subscription with this teacher. Manage your current plan.",
            "agreement":str(active.agreement_id)})
    r=approved(o,actor,version,quantity)
    pending=LessonCycle.objects.filter(agreement__learner=actor,agreement__offer=o,number=1,
        agreement__abandonment__isnull=True,purchase__confirmation__isnull=True,instruction__renew=renew,
        purchase__version=r,purchase__quantity=quantity,ends__gt=timezone.now()).order_by("begins","pk").first()
    if pending:
        CheckoutReceipt.objects.create(request=request,agreement=pending.agreement)
        return pending.agreement
    a=LearningAgreement.objects.create(learner=actor,offer=o,request=request,created=now)
    i=PlanInstruction.objects.create(agreement=a,version=r,quantity=quantity,renew=renew,request=request)
    cycle(a,i,1)
    return a


@transaction.atomic
def abandon(actor,pk):
    actor=owner(actor)
    a=get_object_or_404(LearningAgreement.objects.select_for_update(),pk=pk,learner=actor)
    first=a.cycles.get(number=1)
    if hasattr(first.purchase,"confirmation"):
        raise ValidationError("A decided checkout cannot be abandoned.")
    CheckoutAbandonment.objects.get_or_create(agreement=a)
    return a


@transaction.atomic
def preference(actor,pk,version,quantity,renew,request,previous):
    actor=owner(actor)
    a=get_object_or_404(LearningAgreement.objects.select_for_update(),pk=pk,learner=actor)
    request=uuid5(NAMESPACE_URL,f'l10/preference/{a.pk}/{request}')
    old=a.instructions.filter(request=request).first()
    if old:
        if (old.version.number,old.quantity,old.renew)!=(version,quantity,renew):
            raise ValidationError("This request identifies different terms.")
        return a
    if not a.cycles.filter(number=1,purchase__confirmation__accepted=True).exists():
        raise ValidationError("Renewal preferences are available after initial confirmation.")
    i=a.instructions.latest("pk")
    if i.pk!=previous:
        raise ValidationError("Your preference changed. Refresh before confirming.")
    last=a.cycles.latest("number")
    d=getattr(last.purchase,"confirmation",None)
    if renew and ((d and not d.accepted) or (not d and timezone.now()>=last.ends) or timezone.now()>=boundary(a.created,last.number+1)):
        raise ValidationError("This subscription is not eligible for future renewal.")
    # Withdrawal must never prevent the learner from stopping future renewal.
    r=i.version if not renew and (version,quantity)==(i.version.number,i.quantity) else approved(
        svc.Offer.objects.select_for_update().get(pk=a.offer_id),actor,version,quantity)
    if not same_mandate(a,r):
        raise ValidationError('A subscription cannot change its original teacher or language.')
    PlanInstruction.objects.create(agreement=a,version=r,quantity=quantity,renew=renew,request=request)
    return a


@transaction.atomic
def decide(pk,number,key,accepted):
    """Trusted isolated QA command only. No HTTP route or provider calls."""
    svc.local_only()
    a=get_object_or_404(LearningAgreement.objects.select_for_update(),pk=pk)
    if CheckoutAbandonment.objects.filter(agreement=a).exists():
        raise ValidationError("This checkout was abandoned and cannot be confirmed.")
    c=a.cycles.filter(number=number).first()
    now=timezone.now()
    if c and hasattr(c.purchase,"confirmation"):
        d=c.purchase.confirmation
        if (d.request,d.accepted)!=(key,accepted):
            raise ValidationError("This cycle already has a different decision.")
        return c
    if not a.learner.is_active or a.learner.role!="student":
        raise ValidationError("The learner is not eligible.")
    o=svc.Offer.objects.select_for_update().get(pk=a.offer_id)
    if not c:
        last=a.cycles.latest("number")
        i=a.instructions.latest("pk")
        if (number!=last.number+1 or not i.renew or not getattr(last.purchase,"confirmation",None)
            or not last.purchase.confirmation.accepted or not last.ends<=now<boundary(a.created,number)):
            raise ValidationError("This cycle is not eligible for renewal.")
        if not same_mandate(a,approved(o,a.learner,i.version.number,i.quantity)):
            raise ValidationError('Renewal is unavailable for the original teacher and language.')
        c=cycle(a,i,number)
    if not c.begins<=now<c.ends:
        raise ValidationError("This cycle is outside its confirmation window.")
    if accepted:
        approved(o,a.learner,c.instruction.version.number,c.instruction.quantity)
    try:
        with transaction.atomic():
            svc._confirm(c.purchase,key,accepted)
    except IntegrityError as exc:
        if getattr(getattr(exc.__cause__,"diag",None),"constraint_name",None)!="l10_one_funded_period":
            raise
        raise ValidationError("This period overlaps an existing funded subscription. Manage the existing plan.") from exc
    return c


def describe(a,*,teacher=False):
    records=list(a.cycles.select_related("purchase__confirmation","purchase__version").order_by("-number"))
    last=records[0]
    i=a.instructions.select_related("version").latest("pk")
    d=getattr(last.purchase,"confirmation",None)
    status=("Awaiting confirmation" if not d else "Unsuccessful cycle" if not d.accepted else
        "Active" if timezone.now()<last.ends else "Awaiting renewal" if i.renew else "Ended")
    if not d and timezone.now()>=last.ends:
        status="Confirmation window ended"
    elif status=="Awaiting renewal" and timezone.now()>=boundary(a.created,last.number+1):
        status="Renewal window ended"
    if hasattr(a,"abandonment"):
        status="Abandoned"
    from apps.geo.models import Language
    lang=last.purchase.version.language
    name=Language.objects.filter(pk=lang).values_list("name_en",flat=True).first() or lang
    out=dict(reference=a.pk,teacher=last.purchase.version.teacher_name,language=name,
        learner=a.learner.full_name,quantity=last.purchase.quantity,status=status,starts=last.begins,ends=last.ends)
    if teacher:
        return out
    try:
        published=svc.current(a.offer)
    except Http404:
        published=None
    funded=a.cycles.filter(number=1,purchase__confirmation__accepted=True).exists()
    scheduled=a.cycles.filter(purchase__movements__kind="reserve",purchase__movements__schedule__status="confirmed",purchase__movements__schedule__finishes__gt=timezone.now()).count()
    valid=bool(published and published.pk==i.version_id and i.quantity in published.monthly)
    return dict(**out,scheduled=scheduled,abandoned_at=a.abandonment.at if hasattr(a,"abandonment") else None,
        avatar=last.purchase.version.actor.avatar_url if last.purchase.version.actor_id==a.offer.instructor.user_id and published else "",
        funded=funded,allow_next_terms=bool(funded and published and same_mandate(a,published)),restriction=None if valid else "The teacher or the approved terms for this language are no longer available for renewal.",zone=svc.display_zone(last.purchase,a.learner),offer=a.offer_id,renew=i.renew,previous=i.pk,future_quantity=i.quantity,
        future_revision=i.version.number,renewal_available=valid,
        history=[dict(number=c.number,starts=c.begins,ends=c.ends,**svc.history(c.purchase)) for c in records],
        instructions=list(a.instructions.order_by("-pk").values("quantity","renew","at","version__number")))
