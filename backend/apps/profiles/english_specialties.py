"""Stable offer codes, public labels and exact discovery vocabulary."""

import re

from django.db.models import Q

LEVELS = "A1 A2 B1 B2 C1 C2".split()
GOALS = "general conversation academic business professional interviews international_students developers data_analysts ielts toefl".split()
SKILLS = "grammar vocabulary reading listening speaking writing pronunciation".split()


SPECIALTIES = {
    "general": ("General English", ("general",)),
    "conversation": (
        "Conversational English",
        ("conversation", "conversational", "english conversation", "conversation english"),
    ),
    "business": ("Business English", ("business",)),
    "academic": ("Academic English", ("academic",)),
    "interviews": (
        "Interview Preparation",
        (
            "interview",
            "interviews",
            "job interview",
            "job interviews",
            "interview prep",
            "job interview preparation",
        ),
    ),
    "exam_preparation": (
        "Exam Preparation",
        ("exam", "exams", "exam prep", "english exam preparation"),
    ),
}

# Add approved exam codes here without migrating or reclassifying any offers.
EXAMS = {"general_exam": "General Exam Preparation", "ielts": "IELTS", "toefl": "TOEFL"}


def membership(field, value, limit):
    # Index lookups work on both PostgreSQL and SQLite JSON arrays.
    condition = Q()
    for i in range(limit):
        condition |= Q(**{f"{field}__{i}": value})
    return condition


def keyword_condition(query):
    term = " ".join(re.findall(r"\w+", query.casefold().replace("_", " ")))
    for code, (label, aliases) in SPECIALTIES.items():
        if term in (label.casefold(), *aliases):
            return membership("specializations", code, len(SPECIALTIES))
    for code, label in EXAMS.items():
        exam = code.replace("_", " ")
        terms = {label.casefold(), exam, f"{exam} preparation", f"{exam} prep"}
        if code != "general_exam":
            terms.update({f"{exam} exam", f"{exam} exam preparation"})
        if term in terms:
            return membership("specializations", "exam_preparation", len(SPECIALTIES)) & membership(
                "exam_codes", code, len(EXAMS)
            )
    return (
        Q(display_name__icontains=query)
        | Q(biography__icontains=query)
        | Q(qualifications__icontains=query)
    )


def public_focus(row):
    labels = []
    for code in row.specializations:
        if code not in SPECIALTIES:
            continue
        label = SPECIALTIES[code][0]
        if code == "exam_preparation":
            exams = ", ".join(EXAMS[e] for e in row.exam_codes if e in EXAMS)
            if exams:
                label = f"{label} ({exams})"
        labels.append(label)
    return labels
