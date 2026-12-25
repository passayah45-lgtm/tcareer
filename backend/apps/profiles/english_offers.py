import re
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import transaction
from django.db.models import Case, Q, Value, When
from django.db.models.functions import Lower
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.vary import vary_on_headers
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.geo.models import Currency
from apps.geo.lesson_currency import equivalent, lesson_rate, UNITS
from apps.notifications.teacher_receipts import REJECTION_REASONS, record_decision, record_submission
from apps.users.models import User
from common.audit import AuditService
from common.english import (
    EnglishView,
    StrictInput,
    conflict,
    page,
    require_permission,
    require_role,
    validated,
)
from .language import LEVELS
from .language_access import SUBJECTS, levels, public_learning, require_offer_review, teaching_language
from common.controller_conflicts import review_conflict
from .english_specialties import EXAMS, SPECIALTIES, keyword_condition, membership, public_focus
from .models import InstructorProfile, LanguageTeachingOffer as Offer, LearnerLanguageProfile, TeachingOfferCorrection


ENGLISH_PRICING_CODES = ("GNF", "USD")
CORRECTION_AREAS = {
    "information": "Missing application information", "qualifications": "Qualifications",
    "experience": "Teaching experience", "profile": "Profile details", "documents": "Supporting documents",
}


def pricing_currencies():
    return Currency.objects.filter(is_active=True, code__in=ENGLISH_PRICING_CODES)


def pricing_field(**kwargs):
    return serializers.PrimaryKeyRelatedField(
        queryset=pricing_currencies(),
        error_messages={"does_not_exist": "Select an available pricing currency: GNF or USD."},
        **kwargs,
    )


class OfferInput(StrictInput):
    resubmit_corrections = serializers.BooleanField(required=False)
    edit_token = serializers.CharField(max_length=64, required=False)
    display_name = serializers.CharField(max_length=80)
    biography = serializers.CharField(max_length=1000)
    qualifications = serializers.CharField(max_length=400)
    experience_years = serializers.IntegerField(min_value=0, max_value=80)
    levels = serializers.ListField(
        child=serializers.ChoiceField(LEVELS), allow_empty=False, max_length=6
    )
    specializations = serializers.ListField(
        child=serializers.ChoiceField(list(SPECIALTIES)), allow_empty=False, max_length=len(SPECIALTIES)
    )
    exam_codes = serializers.ListField(child=serializers.ChoiceField(list(EXAMS)), required=False, max_length=len(EXAMS))
    trial_minutes = serializers.IntegerField(min_value=5, max_value=120)
    price = serializers.DecimalField(max_digits=11, decimal_places=3, min_value=Decimal(0))
    currency = pricing_field()
    timezone = serializers.CharField(max_length=64)
    opted_in = serializers.BooleanField(required=True)

    def validate(self, data):
        for field in ("display_name", "biography", "qualifications"):
            if re.search(r"@|https?://|www\.", data[field], re.I):
                raise serializers.ValidationError(
                    {field: "Remove contact details or links from public text."}
                )
        if data.get("exam_codes") and "exam_preparation" not in data["specializations"]:
            raise serializers.ValidationError({"exam_codes": "Select Exam Preparation to specify examinations."})
        for field in ("levels", "specializations", "exam_codes"):
            if field not in data:
                continue
            if len(set(data[field])) != len(data[field]):
                raise serializers.ValidationError({field: "Choose each option only once."})
        amount = data["price"]
        if amount != round(amount, data["currency"].decimal_places):
            raise serializers.ValidationError(
                {"price": "Use the selected currency's decimal places."}
            )
        try:
            ZoneInfo(data["timezone"])
        except (ValueError, ZoneInfoNotFoundError):
            raise serializers.ValidationError(
                {"timezone": "Enter a valid timezone, such as Asia/Kolkata."}
            )
        return data


class Revision(StrictInput):
    revision = serializers.IntegerField(min_value=1)


class PublishInput(StrictInput):
    edit_token = serializers.CharField(max_length=64)


class CorrectionItem(StrictInput):
    area = serializers.ChoiceField(tuple(CORRECTION_AREAS))
    instruction = serializers.CharField(max_length=500)


class Decision(Revision):
    decision = serializers.ChoiceField(["approve", "reject", "suspend", "request_changes"])
    reason = serializers.ChoiceField(choices=tuple(REJECTION_REASONS), required=False)
    items = CorrectionItem(many=True, required=False, allow_empty=False, max_length=5)
    deadline = serializers.DateField(required=False, allow_null=True)
    confidential_note = serializers.CharField(required=False, allow_blank=True, max_length=1500)

    def validate(self, attrs):
        if attrs["decision"] == "request_changes":
            items = attrs.get("items", [])
            if not items or len({i["area"] for i in items}) != len(items):
                raise serializers.ValidationError({"items": "Choose distinct areas and describe each update."})
            if attrs.get("deadline") and attrs["deadline"] < timezone.localdate():
                raise serializers.ValidationError({"deadline": "Choose today or a future date."})
        elif {"items", "deadline", "confidential_note"} & attrs.keys():
            raise serializers.ValidationError("Correction details require a request for changes.")
        if attrs["decision"] == "reject" and "reason" not in attrs:
            raise serializers.ValidationError({"reason": "Choose a reason to share with the teacher."})
        return attrs


class Search(StrictInput):
    min_experience = serializers.IntegerField(min_value=0, max_value=100, required=False)
    min_rating = serializers.IntegerField(min_value=1, max_value=5, required=False)
    timezone = serializers.CharField(max_length=64, required=False)
    availability = serializers.ChoiceField(("free", "week"), required=False)

    def validate_timezone(self, value):
        try:
            return ZoneInfo(value).key
        except (ValueError, ZoneInfoNotFoundError):
            raise serializers.ValidationError("Choose a valid teacher timezone.")

    ratings = serializers.BooleanField(default=False)
    display_currency = serializers.ChoiceField(tuple(UNITS), required=False)
    sort = serializers.ChoiceField(("best_match", "newest", "name"), default="best_match")
    q = serializers.CharField(max_length=80, required=False, allow_blank=True)
    level = serializers.ChoiceField(LEVELS, required=False)
    specialization = serializers.ChoiceField(list(SPECIALTIES), required=False)
    currency = pricing_field(required=False)
    min_price = serializers.DecimalField(11, 3, min_value=Decimal(0), required=False)
    max_price = serializers.DecimalField(11, 3, min_value=Decimal(0), required=False)
    page = serializers.IntegerField(min_value=1, required=False)

    def validate(self, data):
        if {"min_price", "max_price"} & data.keys() and "currency" not in data:
            raise serializers.ValidationError({"currency": "Choose a currency to compare prices."})
        if "max_price" in data and data["max_price"] < data.get("min_price", 0):
            raise serializers.ValidationError(
                {"max_price": "Maximum price must not be below minimum."}
            )
        return data


def eligible(code="en"):
    return Offer.objects.filter(
        instructor__user__role="instructor",
        instructor__user__is_active=True,
        instructor__verification_status="verified",
        opted_in=True,
        currency__in=pricing_currencies(),
        language=teaching_language(code, preparing=True),
    ).filter(
        Q(instructor__verified_until=None) | Q(instructor__verified_until__gte=timezone.localdate())
    )


def published(code="en"):
    return eligible(code).filter(state="published").order_by("display_name", "id")


def order_directory(qs, mode, user, code="en"):
    neutral = (Lower("display_name"), "pk")
    if mode == "newest":
        return qs.order_by("-reviewed_at", *neutral)
    if mode == "name" or not user.is_authenticated or user.role != "student":
        return qs.order_by(*neutral)
    profile = LearnerLanguageProfile.objects.filter(user=user, language_id=code).values(
        "goal", "current_level", "target_level"
    ).first()
    if not profile:
        return qs.order_by(*neutral)

    # Hard search filters have already established eligibility. Only award
    # preference points for explicit overlaps with reviewed, structured claims.
    criteria = []
    goal = profile["goal"]
    if goal in SPECIALTIES:
        criteria.append((membership("specializations", goal, len(SPECIALTIES)), 4))
    elif goal in ("ielts", "toefl"):
        criteria.append((membership("specializations", "exam_preparation", len(SPECIALTIES))
                         & membership("exam_codes", goal, len(EXAMS)), 4))
    current, target = profile["current_level"], profile["target_level"]
    scale = levels(code)
    if current in scale:
        criteria.append((membership("levels", current, len(LEVELS)), 2))
    if target in scale and target != current:
        criteria.append((membership("levels", target, len(LEVELS)), 1))
    if not criteria:
        return qs.order_by(*neutral)
    score = sum((Case(When(condition, then=Value(points)), default=Value(0))
                 for condition, points in criteria), Value(0))
    return qs.alias(match_score=score).order_by("-match_score", *neutral)


def public_data(row):
    return {
        **{
            key: getattr(row, key)
            for key in (
                "display_name",
                "biography",
                "qualifications",
                "experience_years",
                "levels",
                "specializations",
                "exam_codes",
                "trial_minutes",
                "timezone",
            )
        },
        "id": str(row.pk),
        "price": str(row.price),
        "currency": row.currency_id,
        "teaching_focus": public_focus(row) if row.language_id == "en" else [SUBJECTS[c] for c in row.specializations if c in SUBJECTS],
    }


def edit_token(row):
    # Publication changes state without increasing the reviewer's revision.
    return salted_hmac("english.owner-offer.v1", f"{row.pk}:{row.instructor_id}:{row.revision}:{row.state}",
                       algorithm="sha256").hexdigest()


def check_edit_token(row, supplied):
    if not constant_time_compare(edit_token(row), supplied or ""):
        conflict("offer_changed", "Your application has changed. Reload it before saving.")


def owner_data(row):
    statuses = {"draft": "received" if row.opted_in else "private", "approved": "ready_to_publish",
                "published": "published", "rejected": "needs_changes", "suspended": "unavailable"}
    statuses["updates"] = "updates_requested"
    corrections = {}
    if row.state == "updates":
        current = row.correction_requests.values("items","deadline").get(revision=row.revision)
        corrections["corrections"] = {"deadline": current["deadline"], "document_only":
            all(item["area"] == "documents" for item in current["items"]), "items": [
            {"area": CORRECTION_AREAS[item["area"]], "instruction":item["instruction"]} for item in current["items"]]}
    return {**public_data(row), **corrections, "opted_in": row.opted_in, "application_status": statuses[row.state],
            "visible_to_learners": row.state == "published" and published(row.language_id).filter(pk=row.pk).exists()
            and (row.language_id == "en" or row.language.learninglanguage.state == "published"),
            "edit_token": edit_token(row)}


def reviewer_data(row):
    return {
        **public_data(row),
        "revision": row.revision,
        "opted_in": row.opted_in,
        "state": row.state,
    }


def log_transition(request, row, action):
    if (
        AuditService.record(
            actor=request.user,
            action=action,
            target=row,
            request=request,
            metadata={"revision": row.revision},
        )
        is None
    ):
        raise RuntimeError("Required offer audit unavailable")


def offer_values(schema, raw, code):
    if code == "en":
        return validated(schema, raw)
    form = schema(data=raw)
    if schema == Search:
        form.fields["level"].choices = levels(code)
        form.fields["specialization"].choices = SUBJECTS
    else:
        form.fields["levels"].child.choices = levels(code)
        form.fields["specializations"].child.choices = SUBJECTS
        form.fields["exam_codes"].child.choices = []
    form.is_valid(raise_exception=True)
    return form.validated_data


class Options(EnglishView):
    permission_classes = [AllowAny]

    def get(self, request, code="en"):
        teaching_language(code, preparing=True)
        if code != "en":
            return Response(dict(levels=levels(code), specializations=list(SUBJECTS),
                                 specialization_labels=SUBJECTS, examinations={},
                                 currencies=list(pricing_currencies().values_list("code", flat=True))))
        return Response(
            {
                "levels": LEVELS,
                "timezones": list(published().exclude(timezone="").order_by("timezone")
                                  .values_list("timezone",flat=True).distinct()),
                "specializations": list(SPECIALTIES),
                "specialization_labels": {code: label for code, (label, _) in SPECIALTIES.items()},
                "examinations": EXAMS,
                "currencies": list(
                    pricing_currencies()
                    .order_by("code")
                    .values_list("code", flat=True)
                ),
            }
        )


class Teachers(EnglishView):
    permission_classes = [AllowAny]

    @method_decorator(vary_on_headers("Accept"))
    def get(self, request, pk=None, code="en"):
        # The optional representation does not change the search filter URL.
        include_ratings = any(part.strip()=="ratings=1" for part in request.accepted_media_type.split(";")[1:])
        public_learning(code)
        qs = published(code)
        target = request.query_params.get("display_currency")
        if target is not None and target not in UNITS:
            raise serializers.ValidationError({"display_currency":"Choose USD or GNF."})
        rate = lesson_rate() if target else None
        def present(row):
            data = public_data(row)
            if target:
                data["equivalent"] = equivalent(row.price, row.currency_id, target, rate)
            return data
        if pk:
            data=present(get_object_or_404(qs, pk=pk))
            if include_ratings or request.query_params.get("ratings")=="1":
                from .teacher_ratings import quality
                data.update(quality([pk],code)[str(pk)])
            return Response(data)
        args = offer_values(Search, request.query_params, code)
        if args.get("q"):
            term = args["q"]
            qs = qs.filter(keyword_condition(term) if code == "en" else
                           Q(display_name__icontains=term) | Q(biography__icontains=term) | Q(qualifications__icontains=term))
        for arg, field in [
            ("min_experience", "experience_years__gte"),
            ("timezone", "timezone"),
            ("min_price", "price__gte"),
            ("max_price", "price__lte"),
            ("currency", "currency"),
        ]:
            if arg in args:
                qs = qs.filter(**{field: args[arg]})
        for arg, field, length in [
            ("level", "levels", len(LEVELS)),
            ("specialization", "specializations", len(SPECIALTIES)),
        ]:
            if arg in args:
                qs = qs.filter(membership(field, args[arg], length))
        if "min_rating" in args:
            from django.db.models import Avg
            from .teacher_ratings import visible
            matching = visible(code).order_by().values("booking__offer_id").annotate(
                score=Avg("stars")).filter(score__gte=args["min_rating"])
            qs = qs.filter(pk__in=matching.values("booking__offer_id"))
        if args.get("availability"):
            qs = qs.filter(price=0)
            if args["availability"] == "week":
                from .teaching_calendar import available_this_week
                qs = qs.filter(instructor_id__in=available_this_week(qs, timezone.now()))
        response=page(request, order_directory(qs, args["sort"], request.user, code), present)
        if include_ratings or args["ratings"]:
            from .teacher_ratings import quality
            cards=response.data["results"]
            ratings=quality([c["id"] for c in cards],code)
            for c in cards:c.update(ratings[c["id"]])
        return response


class DisplayPreference(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        value = request.user.preferred_currency
        return Response({"currency":value if value in UNITS else None}, headers={"Cache-Control":"private, no-store"})

    def put(self, request):
        class Input(StrictInput):
            currency = serializers.ChoiceField(tuple(UNITS))
        value = validated(Input, request.data)["currency"]
        User.objects.filter(pk=request.user.pk).update(preferred_currency=value)
        return Response({"currency":value}, headers={"Cache-Control":"private, no-store"})


class OwnOffer(EnglishView):
    def get(self, request, code="en"):
        require_role(request.user, "instructor")
        row = Offer.objects.filter(instructor__user=request.user, language=teaching_language(code, preparing=True)).first()
        return Response(owner_data(row) if row else None)

    @transaction.atomic
    def put(self, request, code="en"):
        require_role(request.user, "instructor")
        teaching_language(code, preparing=True)
        data = offer_values(OfferInput, request.data, code)
        owner = User.objects.select_for_update().get(pk=request.user.pk)
        profile, _ = InstructorProfile.objects.get_or_create(user=owner)
        language = teaching_language(code, preparing=True, lock=True)
        row = (
            Offer.objects.select_for_update().filter(instructor=profile, language=language).first()
        )
        token = data.pop("edit_token", None)
        resubmit = data.pop("resubmit_corrections", False)
        if row:
            check_edit_token(row, token)
        elif token is not None:
            conflict("offer_changed", "Reload your application before saving.")
        if row and row.exam_codes and "exam_codes" not in data and "exam_preparation" not in data["specializations"]:
            raise serializers.ValidationError({"exam_codes": "Explicitly clear examinations when removing Exam Preparation."})
        if resubmit and not (row and row.state == "updates" and data["opted_in"]):
            conflict("correction_not_pending", "Reload your current application before resubmitting.")
        if row and all(getattr(row, k) == v for k, v in data.items()):
            if not resubmit:
                return Response(owner_data(row))
            if not all(i["area"] == "documents" for i in row.correction_requests.get(revision=row.revision).items):
                conflict("offer_update_required", "Make the requested updates before resubmitting.")
        if not row:
            row = Offer(instructor=profile, language=language)
        else:
            row.revision += 1
        for key, value in data.items():
            setattr(row, key, value)
        row.state, row.reviewer, row.reviewed_at = "draft", None, None
        row.save()
        log_transition(
            request, row, "english_offer_saved" if row.opted_in else "english_offer_withdrawn"
        )
        if row.opted_in and code == "en":
            record_submission(row, owner, request_id=getattr(request, "trace_id", ""))
        return Response(owner_data(row))


class PublishOffer(EnglishView):
    @transaction.atomic
    def post(self, request, code="en"):
        require_role(request.user, "instructor")
        public_learning(code)
        token = validated(PublishInput, request.data)["edit_token"]
        row = get_object_or_404(
            Offer.objects.select_for_update(), instructor__user=request.user, language=teaching_language(code, preparing=True)
        )
        check_edit_token(row, token)
        if not pricing_currencies().filter(pk=row.currency_id).exists():
            conflict("offer_currency_unavailable", "The teacher must set a new GNF or USD price and submit the offer for review.")
        if (
            row.state not in ("approved", "published")
            or review_conflict(request.user.pk, row.reviewer_id)
            or not eligible(code).filter(pk=row.pk).exists()
        ):
            conflict(
                "offer_not_publishable",
                "Opt in and obtain current instructor and language offer approval first.",
            )
        if row.state != "published":
            row.state = "published"
            row.save(update_fields=["state", "updated_at"])
            log_transition(request, row, "english_offer_published")
        return Response(owner_data(row))


class ReviewOffer(EnglishView):
    def get(self, request, code="en"):
        require_offer_review(request.user, code)
        return page(
            request,
            Offer.objects.filter(language=teaching_language(code, preparing=True), opted_in=True).order_by("-updated_at", "pk"),
            lambda row: {**reviewer_data(row), "instructor_profile_id": str(row.instructor_id),
                         "rejection_reasons": REJECTION_REASONS if code == "en" else {k:v.replace("English", row.language.name_en) for k,v in REJECTION_REASONS.items()}, "correction_areas": CORRECTION_AREAS},
        )

    @transaction.atomic
    def post(self, request, pk, code="en"):
        require_offer_review(User.objects.select_for_update().get(pk=request.user.pk), code)
        data = validated(Decision, request.data)
        row = get_object_or_404(Offer.objects.select_for_update(), pk=pk, language=teaching_language(code, preparing=True))
        if review_conflict(request.user.pk, row.instructor.user_id):
            raise PermissionDenied("A different reviewer must decide your offer.")
        if row.revision != data["revision"]:
            conflict("offer_changed", "Reload the current offer before reviewing it.")
        if row.state == "updates":
            conflict("offer_updates_pending", "Wait for the teacher to resubmit this application.")
        if data["decision"] == "approve":
            if not pricing_currencies().filter(pk=row.currency_id).exists():
                conflict("offer_currency_unavailable", "The teacher must set a new GNF or USD price and submit the offer for review.")
            if row.state == "rejected":
                conflict("offer_revision_required", "The teacher must revise and resubmit this offer.")
            if row.state not in ("draft", "suspended"):
                conflict("offer_not_pending", "This offer already has an approval decision.")
            if not eligible(code).filter(pk=row.pk).exists():
                conflict(
                    "teacher_ineligible", "Current instructor verification and opt-in are required."
                )
            row.state = "approved"
        elif data["decision"] == "reject":
            if row.state != "draft" or not row.opted_in:
                conflict("offer_not_pending", "Only a submitted draft can be rejected.")
            row.state = "rejected"
        elif data["decision"] == "request_changes":
            if row.state != "draft" or not row.opted_in:
                conflict("offer_not_pending", "Only a submitted application can be returned for updates.")
            row.state = "updates"
        else:
            row.state = "suspended"
        row.reviewer, row.reviewed_at = request.user, timezone.now()
        row.revision += 1
        row.save()
        if row.state == "updates":
            TeachingOfferCorrection.objects.create(offer=row, revision=row.revision, reviewer=request.user,
                items=data["items"], deadline=data.get("deadline"), confidential_note=data.get("confidential_note", ""))
        log_transition(request, row, "english_offer_" + row.state)
        if code == "en" and row.state in ("approved", "rejected", "updates"):
            record_decision(row, reason=data.get("reason"), request_id=getattr(request, "trace_id", ""))
        return Response(reviewer_data(row))
