from django.http import Http404
from django.shortcuts import get_object_or_404
from django.db.models import Count,Q,F,Exists,OuterRef,Sum,ExpressionWrapper,DurationField,IntegerField
from django.db.models.functions import Coalesce
from datetime import timedelta
from django.urls import path
from rest_framework import serializers as s
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import MethodNotAllowed
from config.urls import urlpatterns as platform_urls
from common.english import EnglishView, StrictInput, require_role, validated
from apps.geo.lesson_currency import UNITS,equivalent,lesson_rate
from apps.profiles.lesson_reports import private
from . import services as svc
from .models import Change,Movement,Purchase,Revision
from . import scheduling,subscriptions as subs
from .models import LearningAgreement
from django.db import transaction
from django.utils import timezone


class SettingsInput(StrictInput):
    previous=s.IntegerField(min_value=0)
    unit=s.DecimalField(max_digits=11,decimal_places=3)
    minutes=s.IntegerField(min_value=5,max_value=120)
    quantities=s.ListField(child=s.ChoiceField(choices=[1,4,8,12]),allow_empty=True,max_length=4)

    monthly=s.ListField(child=s.ChoiceField(choices=[4,8,12,16]),allow_empty=True,max_length=4,required=False)

    def validate_unit(self,value):
        if value<=0:
            raise s.ValidationError("Enter a price greater than zero.")
        return value


class QuoteInput(StrictInput):
    offer=s.UUIDField()
    version=s.IntegerField(min_value=1)
    quantity=s.ChoiceField(choices=[1,4,8,12])
    request=s.UUIDField()


class LocalView(EnglishView):
    permission_classes=[IsAuthenticated]

    def initial(self,request,*args,**kwargs):
        svc.local_only()
        super().initial(request,*args,**kwargs)


class Teaching(LocalView):
    def get(self,request,offer_id=None):
        if offer_id:
            raise MethodNotAllowed("GET")
        require_role(request.user,"instructor")
        rows=[]
        for o in svc.Offer.objects.filter(instructor__user=request.user).select_related("language").order_by("pk")[:100]:
            owned=Revision.objects.filter(offer=o,actor=request.user).order_by("-number")
            r=owned.first()
            approved=owned.filter(publication__isnull=False).first()
            try:
                eligible=svc.available(o)
            except Http404:
                eligible=False
            rows.append(dict(offer=o.pk,teacher=o.display_name,language=o.language.name_en,currency=o.currency_id,
                eligible=eligible,offer_state=o.state,config=svc.terms(r) if r else None,
                last_approved=approved.number if approved else None,approved_terms=svc.terms(approved) if approved else None,
                approved=bool(eligible and r and hasattr(r,"publication") and r.offer_version==o.revision)))
        funded=Purchase.objects.filter(version__offer__instructor__user=request.user,version__actor=request.user,quantity__gt=1,source='package',
            confirmation__accepted=True,version__offer_id__in=[x["offer"] for x in rows if x["eligible"]],
            confirmation__at__gt=timezone.now()-ExpressionWrapper(F("version__validity_days")*timedelta(days=1),output_field=DurationField())
        ).annotate(used=Coalesce(Sum("movements__units",filter=Q(movements__kind="consume")),0,output_field=IntegerField())).filter(used__lt=F("quantity"))
        lessons=Movement.objects.filter(kind="reserve",schedule__instructor__user=request.user)
        counts=lessons.aggregate(upcoming=Count("pk",filter=Q(schedule__status="confirmed",schedule__begins__gt=timezone.now())),
            completed=Count("pk",filter=Q(schedule__status="completed")))
        counts.update(published=sum(x["eligible"] and x["offer_state"]=="published" for x in rows),packages=funded.count())
        page=s.IntegerField(min_value=1,max_value=1000000).run_validation(request.query_params.get("page",1))
        packages=[dict(learner=p.learner.full_name,language=p.version.offer.language.name_en,quantity=p.quantity,
                       started=p.confirmation.at) for p in funded.select_related("learner","version__offer__language","confirmation")
                  .order_by("-confirmation__at","pk")[(page-1)*20:page*20]]
        subscriptions=[subs.describe(a,teacher=True) for a in LearningAgreement.objects.filter(
            offer__instructor__user=request.user,cycles__number=1,cycles__purchase__version__actor=request.user,
            cycles__purchase__confirmation__accepted=True).distinct().select_related("learner","offer__language").order_by("-created")]
        counts["subscriptions"]=sum(a["status"]=="Active" for a in subscriptions)
        return private({"offers":rows,"counts":counts,"packages":packages,"subscriptions":subscriptions})

    def put(self,request,offer_id=None):
        if not offer_id:
            raise MethodNotAllowed("PUT")
        return private(svc.terms(svc.configure(request.user,offer_id,validated(SettingsInput,request.data))))


class Options(LocalView):
    def get(self,request):
        require_role(request.user,"student")
        rows=[]
        # Only the latest separately approved configuration can be shown.
        ids=Revision.objects.filter(publication__isnull=False).values_list("offer_id",flat=True).distinct()
        for o in svc.Offer.objects.filter(pk__in=ids).select_related("language").order_by("display_name","pk"):
            try:
                r=svc.current(o)
            except Http404:
                continue
            if r and (r.quantities or r.monthly) and o.instructor.user_id!=request.user.pk:
                data=svc.terms(r)
                target=request.query_params.get("display_currency")
                if target in UNITS and target!=r.currency:
                    rate=lesson_rate()
                    for option in [*data["options"],*data["monthly"]]:
                        option["display"]=equivalent(r.unit*option["quantity"],r.currency,target,rate)["amount"]
                rows.append(dict(offer=o.pk,language_name=o.language.name_en,**data))
            if len(rows)>=100:
                break
        return private({"offers":rows})


class Purchases(LocalView):
    def get(self,request,pk=None):
        require_role(request.user,"student")
        rows=Purchase.objects.filter(learner=request.user).select_related("version","confirmation").order_by("-created","pk")
        if pk:
            p=get_object_or_404(rows,pk=pk)
            return private(dict(**svc.history(p),events=list(p.movements.order_by("at").values("kind","units","at")),
                lessons=[card(m,request.user) for m in p.movements.filter(kind="reserve").select_related("schedule","purchase__version")]))
        rows=rows.filter(source="package")
        search=request.query_params.get("search","").strip()
        if search:
            rows=rows.filter(version__teacher_name__icontains=search[:80])
        filters={"quoted":Q(confirmation__isnull=True),"confirmed":Q(confirmation__accepted=True),
                 "failed":Q(confirmation__accepted=False)}
        counts=rows.aggregate(all=Count("pk"),**{k:Count("pk",filter=q) for k,q in filters.items()})
        status=request.query_params.get("status","all")
        if status!="all":
            if status not in filters:
                raise s.ValidationError({"status":"Choose a purchase status."})
            rows=rows.filter(filters[status])
        try:
            page=int(request.query_params.get("page",1))
        except (ValueError,TypeError):
            page=0
        if not 1<=page<=1000000:
            raise s.ValidationError({"page":"Choose a valid page."})
        return private({"purchases":[svc.history(p) for p in rows[(page-1)*20:page*20]],"counts":counts})

    def post(self,request,pk=None):
        if pk:
            raise MethodNotAllowed("POST")
        v=validated(QuoteInput,request.data)
        return private(svc.history(svc.quote(request.user,v["offer"],v["version"],v["quantity"],v["request"])))


display_zone=svc.display_zone


def card(m,actor):
    s=m.schedule
    changes=Change.objects.filter(schedule=s).order_by("at","pk")
    pending=changes.filter(kind="propose",change__isnull=True).last()
    if pending and min(pending.before,pending.after)-timezone.now()<=scheduling.cutoff("move"):pending=None
    from .delivery import observed
    delivered=getattr(m,"delivery",None)
    return dict(id=s.pk,teacher=m.purchase.version.teacher_name,language=m.purchase.version.language,
        minutes=m.purchase.version.minutes,lesson_type="Subscription lesson" if m.purchase.source=="cycle" else "Single lesson" if m.purchase.quantity==1 else "Package lesson",
        can_change=s.status=="confirmed" and s.begins>timezone.now(),
        learner=s.learner.full_name,start=s.begins,end=s.finishes,status=s.status,zone=display_zone(m.purchase,actor),
        review_required=bool(delivered and observed(s)!=delivered.evidence),
        unresolved=s.status=="cancelled" and not s.movement_set.filter(kind="release").exists(),
        proposal=dict(id=pending.pk,start=pending.after,mine=pending.actor_id==actor.pk) if pending else None,
        changes=list(changes.values("kind","before","after","at")))


class ReserveInput(StrictInput):
    start=s.DateTimeField()
    request=s.UUIDField()


class Times(LocalView):
    @transaction.atomic
    def get(self,request,pk):
        p=scheduling.owned(request.user,pk)
        starts=[a for a,b in scheduling.choices(p,timezone.now())] if svc.balance(p)["available"]>0 else []
        return private({"starts":starts,"zone":display_zone(p,request.user)})

    def post(self,request,pk):
        d=validated(ReserveInput,request.data)
        return private(card(scheduling.reserve(request.user,pk,d["start"],d["request"]),request.user))


class ChangeInput(StrictInput):
    urgent=s.BooleanField(default=False)
    action=s.ChoiceField(choices=["cancel","propose","accept","decline"])
    request=s.UUIDField()
    start=s.DateTimeField(required=False)
    reason=s.CharField(max_length=500,required=False,allow_blank=True)
    proposal=s.IntegerField(min_value=1,required=False)


class RegularLessons(LocalView):
    def get(self,request):
        require_role(request.user,"instructor")
        rows=Movement.objects.filter(kind="reserve",schedule__instructor__user=request.user).select_related(
            "purchase__version","schedule__learner")
        funding=s.ChoiceField(choices=["all","cycle","package"]).run_validation(request.query_params.get("funding","all"))
        if funding!="all":rows=rows.filter(purchase__source=funding)
        term=request.query_params.get("search","").strip()[:80]
        if term:
            rows=rows.filter(schedule__learner__full_name__icontains=term)
        status=request.query_params.get("status","all")
        if status in ("completed","cancelled"):rows=rows.filter(schedule__status=status)
        elif status=="upcoming":rows=rows.filter(schedule__status="confirmed",schedule__begins__gt=timezone.now())
        elif status=="rescheduling":
            pending=Change.objects.filter(schedule_id=OuterRef("schedule_id"),kind="propose",change__isnull=True,
                before__gt=timezone.now()+scheduling.cutoff("move"),after__gt=timezone.now()+scheduling.cutoff("move"))
            rows=rows.filter(Exists(pending),schedule__status="confirmed")
        elif status!="all":raise s.ValidationError({"status":"Choose a lesson status."})
        order=s.ChoiceField(choices=["earliest","latest"]).run_validation(request.query_params.get("sort","latest"))
        rows=rows.order_by("schedule__begins" if order=="earliest" else "-schedule__begins","-at","pk")
        page=s.IntegerField(min_value=1,max_value=1000000).run_validation(request.query_params.get("page",1))
        return private({"lessons":[card(m,request.user) for m in rows[(page-1)*20:page*20]],"count":rows.count()})


class EditLesson(LocalView):
    def get(self,request,pk):
        m=scheduling.participant_reservation(request.user,pk)
        now=timezone.now()
        boundary=now+scheduling.cutoff("move")
        starts=([a for a,b in scheduling.choices(m.purchase,now,skip=pk) if a>boundary and a!=m.schedule.begins]
                if m.schedule.status=="confirmed" and m.schedule.begins>boundary else [])
        return private({"starts":starts,"zone":display_zone(m.purchase,request.user)})

    def post(self,request,pk):
        d=validated(ChangeInput,request.data)
        result=scheduling.change(request.user,pk,d.pop("action"),d.pop("request"),**d)
        return private({"change":result.kind})


class StartPlan(QuoteInput):
    quantity=s.ChoiceField(choices=[4,8,12,16])
    renew=s.BooleanField(required=True)


class NextPlan(StrictInput):
    quantity=s.ChoiceField(choices=[4,8,12,16])
    version=s.IntegerField(min_value=1)
    previous=s.IntegerField(min_value=1)
    request=s.UUIDField()
    renew=s.BooleanField(required=True)


class Subscriptions(LocalView):
    def get(self,request):
        require_role(request.user,"student")
        agreements=LearningAgreement.objects.filter(learner=request.user).order_by("-created")
        return private({"subscriptions":[subs.describe(a) for a in agreements]})

    def post(self,request):
        return private(subs.describe(subs.start(request.user,**validated(StartPlan,request.data))))


class AbandonCheckout(LocalView):
    def post(self,request,pk):
        validated(StrictInput,request.data)
        return private(subs.describe(subs.abandon(request.user,pk)))


class FutureTerms(LocalView):
    def post(self,request,pk):
        return private(subs.describe(subs.preference(request.user,pk,**validated(NextPlan,request.data))))


prefix="api/v1/local-packages/"
urlpatterns=[path(prefix+"subscriptions/",Subscriptions.as_view()),
             path(prefix+"subscriptions/<uuid:pk>/abandon/",AbandonCheckout.as_view()),path(prefix+"subscriptions/<uuid:pk>/preference/",FutureTerms.as_view()),path(prefix+"offers/",Options.as_view()),path(prefix+"teaching/",Teaching.as_view()),
             path(prefix+"teaching/<uuid:offer_id>/",Teaching.as_view()),
             path(prefix+"purchases/",Purchases.as_view()),path(prefix+"purchases/<uuid:pk>/",Purchases.as_view()),
             path(prefix+"purchases/<uuid:pk>/times/",Times.as_view()),path(prefix+"lessons/",RegularLessons.as_view()),
             path(prefix+"lessons/<uuid:pk>/changes/",EditLesson.as_view()),*platform_urls]
