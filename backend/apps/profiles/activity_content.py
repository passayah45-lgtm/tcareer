"""Bounded authoring and response contracts for private English lesson practice."""
import json

from django.conf import settings
from rest_framework import serializers as s
from common.english import StrictInput


def words(limit, *, optional=False):
    return s.CharField(max_length=limit, **({"allow_blank": True, "default": ""} if optional else {}))


class AuthorFields(StrictInput):
    def get_fields(self):
        fields = super().get_fields()
        if self.context.get("draft"):
            for field in fields.values():
                if isinstance(field, s.CharField):
                    field.allow_blank = True
        return fields


class Card(AuthorFields):
    word = words(160)
    definition = words(1000)
    example = words(1000)
    pronunciation = words(180, optional=True)
    part_of_speech = words(140, optional=True)
    usage = words(1000, optional=True)


class Flashcards(StrictInput):
    cards = Card(many=True, min_length=1, max_length=24)


CHOICE_KINDS = {"choice", "multi", "boolean"}


def valid_key(kind, expected, choices):
    if kind != "multi":
        return len(expected) == 1 and expected[0] in choices
    return bool(expected) and len(set(expected)) == len(expected) and set(expected).issubset(choices)


class Question(AuthorFields):
    kind = s.ChoiceField(choices=("choice", "multi", "boolean", "short", "blank", "correction", "construction"))
    prompt = words(1600)
    choices = s.ListField(child=words(350), max_length=6, default=list)
    expected = s.ListField(child=words(700), max_length=8, default=list)
    explanation = words(1200, optional=True)
    hint = words(400, optional=True)
    ignore_case = s.BooleanField(default=True)
    normalize_spaces = s.BooleanField(default=True)

    def get_fields(self):
        fields = super().get_fields()
        if self.context.get("draft"):
            fields["choices"].child.allow_blank = True
        return fields

    def to_internal_value(self, data):
        if isinstance(data, dict) and isinstance(data.get("expected"), list):
            # A blank line is a separator, not an alternative answer.
            data = {**data, "expected": [x for x in data["expected"] if not isinstance(x, str) or x.strip()]}
        return super().to_internal_value(data)

    def validate(self, data):
        kind, choices, expected = (data[k] for k in ("kind", "choices", "expected"))
        if kind == "boolean":
            data["choices"] = choices = ["True", "False"]
        if self.context.get("draft") and (kind in CHOICE_KINDS or not choices):
            return data
        if kind in CHOICE_KINDS:
            if len(set(choices)) != len(choices) or len(choices) < 2:
                raise s.ValidationError("Enter at least two distinct choices.")
            if not valid_key(kind, expected, choices):
                raise s.ValidationError("Select the correct answer or answers from the choices.")
        elif choices:
            raise s.ValidationError("Answer choices are only used for choice questions.")
        if kind == "blank" and not expected:
            raise s.ValidationError("Add at least one acceptable answer.")
        return data


class Quiz(AuthorFields):
    questions = Question(many=True, min_length=1, max_length=20)
    kinds = {"choice", "multi", "boolean", "short"}

    def validate_questions(self, value):
        if any(q["kind"] not in self.kinds for q in value):
            raise s.ValidationError("Choose a question type supported by this activity.")
        return value


class Grammar(Quiz):
    kinds = Quiz.kinds | {"blank", "correction", "construction"}


class Reading(Quiz):
    passage_title = words(180)
    passage = words(10000)
    vocabulary = words(2400, optional=True)


class Speaking(AuthorFields):
    topic = words(1200)
    expressions = words(1800, optional=True)
    duration_minutes = s.IntegerField(min_value=1, max_value=30)
    criteria = words(1800, optional=True)

    def get_fields(self):
        fields=super().get_fields()
        if self.context.get("draft"):
            fields["duration_minutes"].allow_null=True
        return fields


SCHEMAS = {"flashcards": Flashcards, "quiz": Quiz, "grammar": Grammar, "reading": Reading, "speaking": Speaking}


class Definition(AuthorFields):
    title = words(120)
    instructions = words(2000, optional=True)
    kind = s.ChoiceField(choices=tuple(SCHEMAS))
    reveal = s.ChoiceField(choices=("manual", "on_end"), default="manual")
    content = s.DictField()

    def validate(self, data):
        raw = data["content"]
        if len(json.dumps(raw, ensure_ascii=False).encode()) > getattr(settings, "CLASSROOM_ACTIVITY_BYTES", 48000):
            raise s.ValidationError("This activity is too long. Split it into smaller activities.")
        schema = SCHEMAS[data["kind"]](data=raw, context=self.context)
        schema.is_valid(raise_exception=True)
        data["content"] = schema.validated_data
        return data


def start_fields(d):
    """Only stable editor control names and authored guidance leave this boundary."""
    issues = {}
    c = d["content"]
    if d["kind"]=="speaking" and not c.get("duration_minutes"):
        issues["duration"]="Enter a speaking duration from 1 to 30 minutes."
    if not d["title"].strip():
        issues["title"] = "Please enter an activity title."
    for key, field, hint in (("passage_title", "passageTitle", "Enter a passage title."),
                             ("passage", "passage", "Enter the reading passage."),
                             ("topic", "topic", "Enter a speaking topic.")):
        if key in c and not c[key].strip():
            issues[field] = hint
    for i, card in enumerate(c.get("cards", [])):
        for key in ("word", "definition", "example"):
            if not card[key].strip():
                issues[f"card-{i}-{key}"] = f"Card {i+1} requires a {key}."
    for i, q in enumerate(c.get("questions", [])):
        n = f"Question {i+1}"
        if not q["prompt"].strip():
            issues[f"prompt-{i}"] = f"{n} requires a question."
        if q["kind"] in CHOICE_KINDS:
            seen = set()
            for j, choice in enumerate(q["choices"]):
                if not choice or choice in seen:
                    issues[f"choice-{i}-{j}"] = f"{n}: enter a distinct answer for choice {j+1}."
                seen.add(choice)
            if len(q["choices"]) < 2:
                issues[f"type-{i}"] = f"{n} requires at least two choices."
            if not valid_key(q["kind"], q["expected"], seen):
                issues[f"answer-{i}"] = f"Select the correct answer for {n}."
        elif q["kind"] == "blank" and not q["expected"]:
            issues[f"expected-{i}"] = f"{n} requires at least one acceptable answer."
    return issues


def public_content(content, show_answers):
    if show_answers or "questions" not in content:
        return content
    return {**content, "questions": [{k: q[k] for k in ("kind", "prompt", "choices")} for q in content["questions"]]}


def evaluate(content, answers):
    questions = content.get("questions", [])
    if len(questions) != len(answers):
        raise s.ValidationError("Answer each question before submitting.")
    outcomes = []
    for q, answer in zip(questions, answers):
        if q["kind"] == "multi":
            if (not isinstance(answer, list) or not 1 <= len(answer) <= len(q["choices"]) or
                    any(not isinstance(item, str) or item not in q["choices"] for item in answer) or
                    len(set(answer)) != len(answer)):
                raise s.ValidationError("Select one or more of the available choices.")
            outcomes.append(set(answer) == set(q["expected"]))
        elif not isinstance(answer, str) or not answer.strip():
            raise s.ValidationError("Answer each question before submitting.")
        elif q["kind"] in ("choice", "boolean"):
            if answer not in q["choices"]:
                raise s.ValidationError("Choose an answer from the available options.")
            outcomes.append(answer in q["expected"])
        elif q["kind"] == "blank":
            def normalize(text):
                text = " ".join(text.split()) if q["normalize_spaces"] else text
                return text.casefold() if q["ignore_case"] else text
            outcomes.append(any(normalize(answer) == normalize(a) for a in q["expected"]))
        else:
            outcomes.append(None)
    correct = outcomes.count(True)
    possible = correct + outcomes.count(False)
    return {"submitted": len(answers), "correct": correct, "incorrect": possible - correct,
            "possible": possible, "results": outcomes}
