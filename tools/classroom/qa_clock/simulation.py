from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from apps.geo.lesson_currency import equivalent, lesson_rate, UNITS
from apps.profiles.english_offers import published
from apps.profiles.qa_timing import model as local_review_model
from apps.profiles.lesson_reports import private
from apps.users.models import User
from common.english import EnglishView, StrictInput, validated, conflict, require_role
from .models import DemoQuote, DemoResult


class QuoteInput(StrictInput):
    request_id = serializers.UUIDField()
    offer = serializers.UUIDField()
    currency = serializers.ChoiceField(tuple(UNITS))


class OutcomeInput(StrictInput):
    request_id = serializers.UUIDField()
    quote = serializers.UUIDField()
    outcome = serializers.ChoiceField(("success","failure"))


def present(q):
    result = getattr(q, "demoresult", None)
    return {"quote":q.pk, "snapshot":q.snapshot, "status":result.outcome if result else "quoted"}


class Simulations(EnglishView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if local_review_model() is None:
            raise NotFound()

    def get(self, request):
        require_role(request.user, "student")
        return private({"offers":list(published().filter(price__gt=0).order_by("pk").values(
            "id","display_name","currency_id","price")[:50]),
            "history":[present(q) for q in DemoQuote.objects.filter(actor=request.user)
                       .select_related("demoresult").order_by("-created_at","pk")[:12]]})

    @transaction.atomic
    def post(self, request):
        require_role(request.user, "student")
        d = validated(QuoteInput, request.data)
        User.objects.select_for_update().get(pk=request.user.pk)
        old = DemoQuote.objects.filter(actor=request.user,request_id=d["request_id"]).first()
        if old:
            if old.offer_id!=d["offer"] or old.snapshot["currency"]!=d["currency"]:
                conflict("quote_changed","Start a new simulation for the changed selection.")
            return private(present(old))
        o = get_object_or_404(published().select_for_update(of=("self",)),pk=d["offer"],price__gt=0)
        rate = lesson_rate()
        price = equivalent(o.price,o.currency_id,d["currency"],rate)
        if price["amount"] is None:
            conflict("rate_unavailable","Conversion is unavailable. Choose the original currency.")
        snapshot = dict(**price,original=format(o.price,"f"),original_currency=o.currency_id,
            usd_to_gnf=str(rate[0]) if rate and o.currency_id!=d["currency"] else None,
            policy="QA simulation only v1",fees="0",total=price["amount"],teacher=o.display_name)
        return private(present(DemoQuote.objects.create(actor=request.user,request_id=d["request_id"],offer=o,snapshot=snapshot)))

    @transaction.atomic
    def put(self, request):
        require_role(request.user, "student")
        d = validated(OutcomeInput, request.data)
        q = get_object_or_404(DemoQuote.objects.select_for_update(),actor=request.user,pk=d["quote"])
        old = DemoResult.objects.filter(quote=q).first()
        if not old:
            result, created = DemoResult.objects.get_or_create(request_id=d["request_id"],
                defaults={"quote":q,"outcome":d["outcome"]})
            if not created and (result.quote_id!=q.pk or result.outcome!=d["outcome"]):
                conflict("result_recorded","Start a new simulation.")
        elif old.request_id!=d["request_id"] or old.outcome!=d["outcome"]:
            conflict("result_recorded","This simulation already has a final result.")
        return private(present(q))

