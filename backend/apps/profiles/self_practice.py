"""Amendment F: a fixed, non-credential exercise, never a placement form."""
import hashlib
import json
import time
from pathlib import Path
from uuid import uuid4

from django.core.cache import cache
from django.db import transaction
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.users.models import User, UserRole
from common.english import EnglishView, conflict, english, require_role

BANK = Path("/run/secrets/tcareer-english-practice.json")
EDITION = "215bdbc67e81b7c13cad3440f5f223148387288870a2dbbb45fcbfed0b9403d4"
SKILLS = ("Grammar", "Vocabulary", "Reading")
WINDOW = 8 * 3600
LIMIT = 10


def exercise():
    # Only the exact founder-authorized practice edition can be served. No authoring API.
    try:
        raw = BANK.read_bytes()
    except OSError:
        raise NotFound() from None
    if hashlib.sha256(raw).hexdigest() != EDITION:
        raise NotFound()
    return json.loads(raw)


def result(bank, record):
    scores = dict.fromkeys(SKILLS, 0)
    review = []
    for item, answer in zip(bank["items"], record["answers"], strict=True):
        scores[item["skill"]] += int(item["key"] == answer)
        review.append({"selected": answer, "correct": item["key"], "why": item["why"],
                       "topic": item["topic"]})
    return {"scores": scores, "total": sum(scores.values()), "review": review,
            "submitted": record["submitted"]}


def snapshot(bank, state):
    response = {"revision": state["revision"], "expires": state["expires"] * 1000,
                "answers": state["answers"], "history": [], "questions": []}
    if state["answers"] is None:
        response["history"] = [result(bank, record) for record in state["history"]]
    if state["answers"] is not None or state["history"]:
        response["questions"] = [
            {"skill": item["skill"], "prompt": item["prompt"], "options": item["options"],
             "text": bank["texts"][item["passage"]] if "passage" in item else None}
            for item in bank["items"]
        ]
    return response


def update(state, body, now):
    if not isinstance(body, dict):
        raise ValidationError("Check your practice request.")
    if body.get("revision") != state["revision"]:
        conflict("practice_changed", "Reload your practice session.")
    action = body.get("action")
    fields = {"action", "revision"}
    if action == "save":
        fields.update(("index", "choice"))
    if set(body) != fields:
        raise ValidationError("Unexpected practice fields.")
    answers = state["answers"]
    if action == "start" and answers is None and len(state["history"]) < LIMIT:
        state["answers"] = [None] * 30
        if not state["expires"]:
            state["expires"] = now + WINDOW
    elif action == "save" and answers is not None:
        i, choice = body["index"], body["choice"]
        if type(i) is not int or not 0 <= i < 30 or type(choice) is not int or not 0 <= choice < 4:
            raise ValidationError("Select one of the available options.")
        answers[i] = choice
    elif action == "submit" and answers is not None:
        if None in answers:
            raise ValidationError("Answer all 30 questions first.")
        state["history"].insert(0, {"answers": answers, "submitted": now * 1000})
        state["answers"] = None
    else:
        conflict("practice_changed", "Reload your practice session.")
    state["revision"] = uuid4().hex


class SelfPractice(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return self.session(request, False)

    def post(self, request):
        return self.session(request, True)

    @transaction.atomic
    def session(self, request, write):
        require_role(request.user, UserRole.STUDENT)
        english()
        bank = exercise()
        # Serialize concurrent edits for this learner across web workers, like Practice.
        if write:
            actor = User.objects.select_for_update().get(pk=request.user.pk)
            require_role(actor, UserRole.STUDENT)
        key = f"english:self-practice:{EDITION}:{request.user.pk}"
        state = cache.get(key)
        now = int(time.time())
        if not state or state["expires"] <= now:
            state = {"answers": None, "revision": "new", "history": [], "expires": 0}
        if write:
            update(state, request.data, now)
            cache.set(key, state, timeout=state["expires"] - now)
        return Response(snapshot(bank, state))
