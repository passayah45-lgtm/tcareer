"""Relationship-specific reviews. Public reads never serialize identities or incident evidence."""
from django.db import transaction
from django.contrib.auth.models import Permission
from django.http import Http404
from django.db.models import Avg, Count, Exists, F, OuterRef, Q
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from common.english import EnglishView, StrictInput, conflict, page, require_role, validated
from .booking_models import TrialBooking
from .classroom_models import LessonFinding
from .education_models import TeacherRating, RatingEvent
from .english_offers import published
from .language_access import public_learning
from .models import LanguageTeachingOffer
from .english_study import demo
from . import qa_timing


def qualifying(local, code="en"):
    finding=LessonFinding.objects.filter(booking_id=OuterRef("pk"),scheduled_start=Coalesce(OuterRef("scheduled_start"),OuterRef("start")),
        closed_at__lte=timezone.now(),original_seconds__gt=0,outcome__in=["attended","partial"])
    rows=TrialBooking.objects.filter(status="completed",offer__in=published(code),instructor_id=F("offer__instructor_id")).exclude(
        learner_id=F("instructor__user_id")).filter(Exists(finding))
    if qa_timing.model():return rows.filter(review_clock__isnull=not local)
    return rows.none() if local else rows


def visible(code="en"):
    return TeacherRating.objects.filter(visible=True,local_qa=False,booking__in=qualifying(False, code),
        booking__learner_id=F("learner_id"),booking__instructor_id=F("instructor_id"))


def quality(offers, code):
    summaries = {str(pk): {"rating":None, "quality":{"language":code, "completed":0,
                                                        "distribution":[0]*5}} for pk in offers}
    if not summaries:
        return summaries
    # Group lessons separately: joining reviews would multiply counts or omit
    # completed lessons for which the learner chose not to leave feedback.
    lessons = qualifying(False, code).filter(offer_id__in=summaries).order_by().values("offer_id")
    for row in lessons.annotate(total=Count("pk")):
        summaries[str(row["offer_id"])]["quality"]["completed"] = row["total"]
    bins = {f"n{i}":Count("pk", filter=Q(stars=i)) for i in range(1,6)}
    reviews = visible(code).filter(booking__offer_id__in=summaries).order_by().values("booking__offer_id")
    for row in reviews.annotate(total=Count("pk"), average=Avg("stars"), **bins):
        summary = summaries[str(row["booking__offer_id"])]
        summary["rating"] = {"count":row["total"], "average":round(row["average"],1)}
        summary["quality"]["distribution"] = [row[f"n{i}"] for i in range(1,6)]
    return summaries


def excerpt(r):
    return dict(id=r.pk,stars=r.stars,comment=r.comment,date=r.created_at,response=r.response if r.response_visible else "",verified=True)


class PublicReviews(EnglishView):
    permission_classes=[AllowAny]
    def get(self,request,pk,code="en"):
        public_learning(code)
        offer=get_object_or_404(published(code),pk=pk)
        rows=visible(code).filter(booking__offer=offer)
        stars=request.query_params.get("stars")
        if stars is not None:
            if stars not in ("1","2","3","4","5"):
                raise s.ValidationError({"stars":"Choose a rating from 1 to 5."})
            rows=rows.filter(stars=int(stars))
        return page(request,rows.order_by("-created_at","pk"),excerpt)


def moderator(u):
    if not (u.is_active and u.is_staff):
        return False
    return Permission.objects.filter(Q(user=u)|Q(group__user=u), content_type__app_label="profiles",
        content_type__model="teacherrating", codename="moderate_teacher_rating").exists()


def staff_only(u):
    if not moderator(u): raise PermissionDenied()


class ReviewInput(StrictInput):
    stars=s.IntegerField(min_value=1,max_value=5)
    comment=s.CharField(max_length=1200,allow_blank=True,default="")
    version=s.IntegerField(min_value=0)


class DecisionInput(StrictInput):
    action=s.ChoiceField(choices=["respond","report","appeal","publish","hide","publish_reply","reject_reply","dismiss"])
    text=s.CharField(max_length=800)
    version=s.IntegerField(min_value=1,required=False)


def record(r,u,action,**evidence):
    RatingEvent.objects.create(rating=r,actor=u,kind=action,version=r.version,evidence=evidence)


def private_review(r, *, show_pending_response=False):
    return dict(id=r.pk,instructor_id=r.instructor_id,teacher=r.booking.teacher_name,stars=r.stars,comment=r.comment,
                response=r.response if show_pending_response or r.response_visible else "",
                visible=r.visible,response_visible=r.response_visible,version=r.version,demo=r.local_qa)


class ManageReviews(EnglishView):
    permission_classes=[IsAuthenticated]
    def get(self,request,queue=False):
        u=request.user
        local=demo()
        rows=TeacherRating.objects.filter(local_qa=local, booking__offer__language_id="en").select_related("booking").order_by("-updated_at","pk")
        if queue:
            staff_only(u)
            def moderation_item(r):
                return {**private_review(r,show_pending_response=True),"events":list(r.events.order_by("-created_at","-pk").values("kind","evidence","created_at")[:20])}
            return page(request,rows,moderation_item)
        if request.query_params.get("quality") == "1":
            require_role(u, "instructor")
            offers = LanguageTeachingOffer.objects.filter(instructor__user=u).select_related("language").order_by("language_id")
            if not offers.exists():
                raise PermissionDenied()
            languages = [{"code":o.language_id, "name":o.language.name_en} for o in offers]
            code = request.query_params.get("language", languages[0]["code"])
            offer = get_object_or_404(offers, language_id=code)
            try:
                public_learning(code)
                listed = published(code).filter(pk=offer.pk).exists()
            except Http404:
                listed = False
            return Response({"languages":languages, "code":code, "offer":offer.pk,
                             "public":quality([offer.pk], code)[str(offer.pk)] if listed else None})
        if u.role=="student":
            require_role(u,"student")
            bookings=qualifying(local).filter(learner=u).order_by("-end","pk")
            return Response(dict(demo=local,can_moderate=moderator(u),eligible=list(bookings.values("pk","teacher_name","instructor_id")[:100]),
                  reviews=[private_review(r) for r in rows.filter(learner=u)[:100]]))
        require_role(u,"instructor")
        return Response(dict(demo=local,can_moderate=moderator(u),eligible=[],reviews=[private_review(r,show_pending_response=True) for r in rows.filter(instructor__user=u).filter(
            # Never disclose an unmoderated learner comment to the teacher.
            visible=True)[:100]],appealable=list(rows.filter(instructor__user=u,visible=False,
            events__kind="publish").distinct().values_list("pk",flat=True)[:100])))

    @transaction.atomic
    def put(self,request,booking):
        u=request.user
        require_role(u,"student")
        d=validated(ReviewInput,request.data)
        b=get_object_or_404(qualifying(demo()).select_for_update(of=("self",)),pk=booking,learner=u)
        r,created=TeacherRating.objects.select_for_update().get_or_create(learner=u,instructor_id=b.instructor_id,local_qa=demo(),
                  defaults=dict(booking=b,stars=d["stars"],comment=d["comment"]))
        if d["version"]!=(0 if created else r.version):conflict("review_changed","Reload the review before editing.")
        if not created:
            if r.booking.offer.language_id != b.offer.language_id:
                conflict("review_language", "Your existing review belongs to another teaching language. It has not been changed.")
            r.stars=d["stars"];r.comment=d["comment"];r.visible=False;r.response_visible=False;r.response="";r.version+=1
            r.booking=b;r.save()
        record(r,u,"write",stars=r.stars,comment=r.comment)
        return Response(private_review(r))

    @transaction.atomic
    def post(self,request,pk):
        u=request.user
        d=validated(DecisionInput,request.data)
        action=d["action"]
        rows=TeacherRating.objects.select_for_update(of=("self",)).select_related("instructor","booking").filter(
            local_qa=demo(), booking__offer__language_id="en")
        if action in ("respond","appeal"):
            require_role(u,"instructor")
            rows=rows.filter(instructor__user=u)
        elif action=="report":
            rows=rows.filter(visible=True)
            if not demo(): rows=rows.filter(pk__in=visible().values("pk"))
        else:staff_only(u)
        r=get_object_or_404(rows,pk=pk)
        if action in ("report","appeal"):
            if action=="appeal" and not r.events.filter(kind="publish").exists():raise PermissionDenied()
            if not r.events.filter(actor=u,version=r.version,kind=action).exists():record(r,u,action,reason=d["text"])
            return Response({"received":True})
        if d.get("version")!=r.version:conflict("review_changed","Reload the review before editing.")
        if action=="respond":
            if not r.visible:raise PermissionDenied()
            r.response=d["text"];r.response_visible=False
        else:
            if u.pk in (r.learner_id,r.instructor.user_id):raise PermissionDenied()
            if action in ("publish","publish_reply") and not qualifying(r.local_qa).filter(pk=r.booking_id).exists():
                raise s.ValidationError("This interaction is no longer eligible.")
            if action=="publish":r.visible=True
            elif action=="hide":r.visible=r.response_visible=False
            elif action=="publish_reply":
                if not r.response or not r.visible:raise s.ValidationError("There is no publishable response.")
                r.response_visible=True
            elif action=="reject_reply":r.response_visible=False
        r.version+=1;r.save()
        record(r,u,action,**({"response":r.response} if action=="respond" else {"reason":d["text"]}))
        return Response(private_review(r))
