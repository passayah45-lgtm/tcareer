"""Professional subjects are shared; English discovery only reads live English editions."""
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.db.models import OuterRef, Subquery
from django.shortcuts import get_object_or_404
from rest_framework import serializers as s
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.courses.models import CourseReview, Enrollment
from apps.courses.services import CourseService, ProgressService
from common.english import EnglishView, StrictInput, conflict, validated
from .education_models import ProfessionalCategory
from .english_specialties import LEVELS

# Stable presentation keys only; the client never renders configured URLs or markup.
SEED_ICONS = dict(zip(("job-interview-english","business-english","information-technology","data-science-and-analytics",
    "healthcare","mining-and-geology","engineering","banking-and-finance","tourism-and-hospitality","aviation",
    "education-and-research","agriculture","logistics-and-transportation","law-and-public-administration","entrepreneurship"),
    ("speech","briefcase","computer","chart","medical","mining","tools","bank","hotel","plane","education","sprout","truck","law","idea")))
ICON_KEYS = tuple(sorted(set(SEED_ICONS.values())))


def course_options():
    latest = CourseReview.objects.filter(course_id=OuterRef("pk")).order_by("-created_at", "-pk")
    return CourseService.get_published_courses().annotate(
        decision=Subquery(latest.values("status")[:1])
    ).filter(decision__in=("approved", "published"))


def category_card(row):
    return dict(id=row.pk, name=row.name, description=row.description, industry=row.industry,
                icon=row.icon or SEED_ICONS.get(row.seed_key,"briefcase"),
                parent=row.parent_id, position=row.position, archived=row.archived, version=row.version)


def public_subject(row):
    return dict(id=row.pk, name=row.name, description=row.description, industry=row.industry,
                icon=row.icon or SEED_ICONS.get(row.seed_key,"briefcase"),course_count=0)


def live_career_courses():
    from .academics import available
    active = {str(pk) for pk in ProfessionalCategory.objects.filter(archived=False).values_list("pk", flat=True)}
    editions = available().filter(kind="curriculum", live__content__has_key="professional_courses")
    ids = {cid for categories, courses in editions.values_list("live__content__professional_categories",
            "live__content__professional_courses") if active.intersection(categories or []) for cid in courses}
    return course_options().filter(pk__in=ids)


class CategoryInput(StrictInput):
    icon = s.ChoiceField(choices=ICON_KEYS, required=False)
    name = s.CharField(max_length=100)
    description = s.CharField(max_length=500, allow_blank=True, required=False)
    industry = s.CharField(max_length=100, allow_blank=True, required=False)
    parent = s.UUIDField(allow_null=True, required=False)
    position = s.IntegerField(min_value=0, max_value=1000000, required=False)
    archived = s.BooleanField(required=False)
    version = s.IntegerField(min_value=1, required=False)


def can_manage(user):
    from .academics import rights
    return rights(user, "")["publish"]


class Manage(EnglishView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not can_manage(request.user):
            raise PermissionDenied()
        return Response([category_card(row) for row in ProfessionalCategory.objects.all()])

    @transaction.atomic
    def post(self, request, pk=None):
        actor = get_user_model().objects.select_for_update().get(pk=request.user.pk)
        if not can_manage(actor):
            raise PermissionDenied()
        if connection.vendor == "postgresql":
            # Serialize hierarchy edits, including competing moves of different parents.
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(74139, 9)")
        data = validated(CategoryInput, request.data)
        row = get_object_or_404(ProfessionalCategory, pk=pk) if pk else ProfessionalCategory()
        if pk and data.pop("version", None) != row.version:
            conflict("category_changed", "This category changed. Reload before saving.")
        if not pk and "version" in data:
            raise s.ValidationError({"version": "Reload the directory and try again."})
        if ProfessionalCategory.objects.filter(name__iexact=data["name"]).exclude(pk=row.pk).exists():
            raise s.ValidationError({"name": "A category already uses this name."})
        if "parent" in data:
            ancestor = parent_id = data.pop("parent")
            seen = {row.pk}
            while ancestor:
                if ancestor in seen:
                    raise s.ValidationError({"parent": "Choose a parent outside this category's branch."})
                seen.add(ancestor)
                parent = ProfessionalCategory.objects.filter(pk=ancestor).first()
                if not parent:
                    raise s.ValidationError({"parent": "Choose an existing parent category."})
                ancestor = parent.parent_id
            row.parent_id = parent_id
        for field, value in data.items():
            setattr(row, field, value)
        if pk:
            row.version += 1
        row.save()
        AuditLog.objects.create(actor=actor, action="professional_category.updated" if pk else "professional_category.created",
                                target_type="professional_category", target_id=str(row.pk),
                                metadata={"version": row.version, "archived": row.archived})
        return Response(category_card(row), status=200 if pk else 201)


class Filters(StrictInput):
    search = s.CharField(max_length=120, required=False)
    industry = s.CharField(max_length=100, required=False)
    level = s.ChoiceField(choices=LEVELS, required=False)


class Catalogue(EnglishView):
    permission_classes = [AllowAny]

    def get(self, request, pk=None):
        from .academics import discovery
        from .english_study import resources
        f = validated(Filters, request.query_params.dict())
        categories = ProfessionalCategory.objects.filter(archived=False)
        category = get_object_or_404(categories, pk=pk) if pk else None
        industries = sorted(set(categories.exclude(industry="").values_list("industry", flat=True)))
        if category:
            categories = categories.filter(pk=pk)
        if f.get("industry"):
            categories = categories.filter(industry__iexact=f["industry"])
        subjects = {str(row.pk): public_subject(row) for row in categories}
        editions = discovery().filter(live__content__has_key="professional_categories")
        if category:
            editions = editions.filter(live__content__professional_categories__contains=[str(pk)])
        if "level" in f:
            editions = editions.filter(live__content__level=f["level"])
        query = f.get("search", "").casefold()
        material, associations, matched = [], {}, set()
        member_ids = {}
        for item in editions.order_by("live__content__title", "pk"):
            d = item.live.content
            keys = subjects.keys() & set(d["professional_categories"])
            if not keys:
                continue
            by_subject = any(query in subjects[k]["name"].casefold() for k in keys)
            # The LMS catalogue is public; existing academic-library records require sign-in.
            if request.user.is_authenticated and (by_subject or query in d["title"].casefold()):
                material.append(dict(id=item.pk, title=d["title"], kind=item.kind, level=d["level"], demo=item.local_qa))
                matched.update(keys)
            for course_id in d.get("professional_courses", []):
                associations.setdefault(course_id, set()).update(keys)
            for module in d.get("modules", []):
                for member in module.get("resources", []):
                    member_ids.setdefault(member, set()).update(keys)
        for rid, cid in resources().filter(pk__in=member_ids, course__isnull=False).values_list("pk", "course_id"):
            associations.setdefault(str(cid), set()).update(member_ids[str(rid)])
        enrolled = {}
        if request.user.is_authenticated:
            enrolled = {str(e.course_id): e for e in Enrollment.objects.select_related("course").filter(
                user=request.user, course_id__in=associations, status__in=("active", "completed"))}
        courses = []
        for course in course_options().filter(pk__in=associations).order_by("title","pk"):
            keys = associations[str(course.pk)]
            if query not in course.title.casefold() and not any(query in subjects[k]["name"].casefold() for k in keys):
                continue
            matched.update(keys)
            e = enrolled.get(str(course.pk))
            for key in keys:
                subjects[key]["course_count"] += 1
            courses.append(dict(title=course.title, slug=course.slug, level=course.get_level_display(),status=e.status if e else None,
                                progress=ProgressService.get_course_progress(e) if e else None))
        shown = [v for k,v in subjects.items() if (not query or query in v["name"].casefold() or k in matched)
                 and (not f.get("level") or k in matched)]
        return Response(dict(category=subjects.get(str(pk),public_subject(category)) if category else None, categories=shown,
                             industries=industries, levels=LEVELS, courses=courses, materials=material))
