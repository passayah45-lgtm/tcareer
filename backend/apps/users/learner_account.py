"""Personal learning data, independent of portfolio visibility and recruiting."""
from django.conf import settings
from django.core.files.uploadhandler import MemoryFileUploadHandler
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, OpenApiTypes
from rest_framework import serializers
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.certificates.models import Certificate
from apps.courses.models import EnrollmentStatus
from apps.geo.models import Country, Language
from apps.profiles import learner_photos
from apps.profiles.models import LearnerProfile
from common.permissions import IsStudent
from common.throttles import AuthRateThrottle
from .models import EmailVerificationToken, User, UserRole
from .serializers import UserSerializer


class StrictFields(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict) or not data or set(data) - set(self.fields):
            raise serializers.ValidationError({"non_field_errors": ["Unexpected or missing field."]})
        return super().to_internal_value(data)


class Details(StrictFields):
    first_name = serializers.CharField(max_length=255)
    last_name = serializers.CharField(max_length=255, allow_blank=True)
    phone = serializers.RegexField(r"^\+?[0-9][0-9 ()-]{5,28}[0-9]$", allow_blank=True)
    country = serializers.CharField(max_length=2, allow_blank=True)
    city = serializers.CharField(max_length=100, allow_blank=True)
    date_of_birth = serializers.DateField(allow_null=True)
    preferred_language = serializers.CharField(max_length=10, allow_blank=True)
    bio = serializers.CharField(max_length=1000, allow_blank=True)
    learning_interests = serializers.CharField(max_length=300, allow_blank=True)
    learning_goals = serializers.CharField(max_length=1000, allow_blank=True)

    def validate_phone(self, value):
        if value and not 7 <= sum(c.isdigit() for c in value) <= 15:
            raise serializers.ValidationError("Use 7 to 15 digits.")
        return value

    def validate_date_of_birth(self, value):
        if value and value >= timezone.localdate():
            raise serializers.ValidationError("Enter a date before today.")
        return value

    def validate(self, attrs):
        user = self.context["user"]
        for key, previous, table in (("country", user.current_country, Country),
                                     ("preferred_language", user.preferred_language, Language)):
            value = attrs.get(key)
            if value and value != previous and not table.objects.filter(pk=value, is_active=True).exists():
                raise serializers.ValidationError({key: "Select an available option."})
        return attrs


def names(user, profile):
    value = user.full_name.strip()
    split = profile.given_name_length if profile else None
    if split and (len(value) == split or value[split:split+1] == " "):
        return value[:split], value[split:].strip()
    first, _, last = value.partition(" ")
    return first, last.strip()


def locked_student(request):
    user = User.objects.select_for_update().get(pk=request.user.pk)
    if not user.is_active or user.role != UserRole.STUDENT:
        raise PermissionDenied()
    return user


def snapshot(user):
    profile = getattr(user, "learner_profile", None)
    first, last = names(user, profile)
    enrollments = user.enrollments.all()
    finished = enrollments.filter(status=EnrollmentStatus.COMPLETED)
    awards = Certificate.objects.filter(user=user, is_revoked=False)
    return {
        "account": UserSerializer(user).data,
        "email_verified": user.is_email_verified,
        "photo_available": learner_photos.available(),
        "details": {
            "first_name": first, "last_name": last, "country": user.current_country,
            "preferred_language": user.preferred_language,
            "date_of_birth": getattr(profile, "date_of_birth", None),
            **{key: getattr(profile, key, "") or "" for key in ("phone", "city", "bio", "learning_interests", "learning_goals")},
        },
        "countries": list(Country.objects.filter(is_active=True).values_list("code", "name_en")),
        "languages": list(Language.objects.filter(is_active=True).values_list("code", "name_en")),
        "learning": {
            "active": enrollments.filter(status=EnrollmentStatus.ACTIVE).count(),
            "completed": finished.count(), "certificates": awards.count(),
            "courses": list(finished.order_by("-completed_at", "-created_at").values(
                "id", "course__title", "completed_at")[:5]),
            "awards": list(awards.order_by("-issued_at").values("id", "course__title", "issued_at")[:5]),
        },
    }


class MyProfile(APIView):
    permission_classes = (IsAuthenticated, IsStudent)

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(snapshot(request.user))

    @extend_schema(request=Details, responses=OpenApiTypes.OBJECT)
    @transaction.atomic
    def patch(self, request):
        user = locked_student(request)
        form = Details(data=request.data, partial=True, context={"user": user})
        form.is_valid(raise_exception=True)
        values = dict(form.validated_data)
        profile, _ = LearnerProfile.objects.get_or_create(user=user, defaults={"country_code": user.current_country})
        if "first_name" in values or "last_name" in values:
            first, last = names(user, profile)
            first = values.pop("first_name", first)
            last = values.pop("last_name", last)
            user.full_name = f"{first} {last}".strip()
            if not first or len(user.full_name) > 255 or "\n" in user.full_name or "\r" in user.full_name:
                raise serializers.ValidationError({"first_name": "Use a single line of up to 255 characters."})
            values["given_name_length"] = len(first)
        if "country" in values:
            user.current_country = values.pop("country")
            values["country_code"] = user.current_country
        user.preferred_language = values.pop("preferred_language", user.preferred_language)
        user.save(update_fields=["full_name", "current_country", "preferred_language", "updated_at"])
        for field, value in values.items():
            setattr(profile, field, value)
        profile.save(update_fields=[*values, "updated_at"])
        return Response(snapshot(user))


class PhotoUpload(StrictFields):
    photo = serializers.FileField()


class PhotoMemoryHandler(MemoryFileUploadHandler):
    def handle_raw_input(self, input_data, META, content_length, boundary, encoding=None):
        # Bound the whole multipart request before accepting any file bytes.
        if not 0 < content_length <= learner_photos.MAX_SIZE + 65536:
            raise serializers.ValidationError("Choose a photo up to 5 MB.")
        self.activated = True


class MyPhoto(APIView):
    permission_classes = (IsAuthenticated, IsStudent)
    parser_classes = (MultiPartParser,)

    @extend_schema(responses={(200, "image/jpeg"): OpenApiTypes.BINARY})
    def get(self, request):
        return learner_photos.read_photo(request.user)

    @extend_schema(request=PhotoUpload, responses=UserSerializer)
    def put(self, request):
        if not learner_photos.available():
            raise learner_photos.PhotoUnavailable()
        request.upload_handlers[:] = [PhotoMemoryHandler(request)]
        form = PhotoUpload(data=request.data)
        form.is_valid(raise_exception=True)
        if len(request.FILES.getlist("photo")) != 1:
            raise serializers.ValidationError("Choose one photo.")
        return self.write(request, learner_photos.normalized(form.validated_data["photo"]))

    @extend_schema(responses=UserSerializer)
    def delete(self, request):
        return self.write(request, None)

    @transaction.atomic
    def write(self, request, data):
        user = locked_student(request)
        profile, _ = LearnerProfile.objects.get_or_create(user=user, defaults={"country_code": user.current_country})
        learner_photos.replace(user, profile, data)
        return Response(UserSerializer(user).data)


class AddressRequest(StrictFields):
    email = serializers.EmailField(required=False, max_length=254)
    token = serializers.CharField(required=False, max_length=128)


def deliver_code(user, address, confirmed):
    token = EmailVerificationToken.create_for_user(user, next_email=address, current_confirmed=confirmed)
    recipient = address if confirmed else user.email
    if settings.EMAIL_BACKEND.endswith("console.EmailBackend"):
        raise APIException("Email verification is unavailable.")
    message = (f"Enter this code in My profile to confirm changing your T-Career email to {address}:\n\n"
               f"{token}\n\nIt expires in 15 minutes. If you did not request this change, do not share the code.")
    try:
        delivered = send_mail("Confirm your T-Career email change", message, settings.DEFAULT_FROM_EMAIL, [recipient])
    except Exception:
        delivered = False
    if not delivered:
        raise APIException("We could not deliver a verification code.")
    return Response({"step": "new" if confirmed else "current"})


class ChangeEmail(APIView):
    permission_classes = (IsAuthenticated, IsStudent)
    throttle_classes = (AuthRateThrottle,)

    @extend_schema(request=AddressRequest, responses=OpenApiTypes.OBJECT)
    @transaction.atomic
    def post(self, request):
        user = locked_student(request)
        if not user.is_email_verified:
            raise PermissionDenied("Verify your current email before changing it.")
        form = AddressRequest(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        if len(data) != 1:
            raise serializers.ValidationError("Provide one address or one code.")
        if "email" in data:
            address = data["email"].lower()
            if address == user.email.lower():
                raise serializers.ValidationError("Choose a different address.")
            return deliver_code(user, address, False)
        token = EmailVerificationToken.validate(data["token"], for_update=True, change_user=user)
        if not token:
            raise serializers.ValidationError("This code is invalid or expired.")
        token.consume()
        if not token.current_confirmed:
            return deliver_code(user, token.next_email, True)
        if User.objects.filter(email__iexact=token.next_email).exists():
            return Response({"detail": "This address cannot be used."}, status=400)
        try:
            with transaction.atomic():
                user.email = token.next_email
                user.save(update_fields=["email", "updated_at"])
        except IntegrityError:
            return Response({"detail": "This address cannot be used."}, status=400)
        user.password_reset_tokens.filter(used_at=None).update(used_at=timezone.now())
        user.email_verification_tokens.filter(used_at=None).update(used_at=timezone.now())
        return Response({"step": "complete", "account": UserSerializer(user).data})
