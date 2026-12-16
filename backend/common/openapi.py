"""Documentation only. Runtime authorization remains in the existing authenticator."""
from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme
from drf_spectacular.openapi import AutoSchema
from drf_spectacular.utils import inline_serializer
from rest_framework import serializers


def success_body(name, **fields):
    """Document StandardRenderer's success envelope, not the internal Response."""
    return inline_serializer(name=name+"Response", fields={
        "success": serializers.BooleanField(),
        "data": inline_serializer(name=name+"Data", fields=fields),
        "errors": serializers.DictField(),
        "meta": serializers.DictField(),
    })


DETAIL_RESPONSE = success_body("DetailMessage", detail=serializers.CharField())


class SessionScheme(SimpleJWTScheme):
    target_class = "apps.users.session_security.SessionAuthentication"


# Pin previously published numeric suffixes by route. Do not let adding or
# sorting another path silently rename existing clients' operations.
STABLE_IDS = {
    ("GET", "/api/v1/ai/history/{lesson_id}/"): "ai_history_retrieve_2",
    ("GET", "/api/v1/ai/interview/sessions/{session_id}/"): "ai_interview_sessions_retrieve_2",
    ("GET", "/api/v1/careers/portfolio/me/projects/{project_id}/"): "careers_portfolio_me_projects_retrieve_2",
    ("GET", "/api/v1/careers/resumes/{resume_id}/"): "careers_resumes_retrieve_2",
    ("GET", "/api/v1/courses/{course_id}/lessons/{lesson_id}/"): "courses_lessons_retrieve_2",
    ("GET", "/api/v1/courses/{slug}/"): "courses_retrieve_2",
    ("GET", "/api/v1/english/lessons/{id}/"): "english_lessons_retrieve_2",
    ("GET", "/api/v1/english/lessons/{id}/homework/{aid}/"): "english_lessons_homework_retrieve_2",
    ("GET", "/api/v1/english/messages/{id}/"): "english_messages_retrieve_2",
    ("GET", "/api/v1/english/placement/attempts/{id}/"): "english_placement_attempts_retrieve_2",
    ("GET", "/api/v1/english/reviews/forms/{id}/"): "english_reviews_forms_retrieve_2",
    ("GET", "/api/v1/english/study/academic/desk/{id}/"): "english_study_academic_desk_retrieve_2",
    ("GET", "/api/v1/english/study/academic/library/{id}/"): "english_study_academic_library_retrieve_2",
    ("GET", "/api/v1/english/study/attempts/{id}/"): "english_study_attempts_retrieve_2",
    ("GET", "/api/v1/english/study/professions/{id}/"): "english_study_professions_retrieve_2",
    ("GET", "/api/v1/english/teachers/{id}/"): "english_teachers_retrieve_2",
    ("GET", "/api/v1/geo/countries/{code}/"): "geo_countries_retrieve_2",
    ("GET", "/api/v1/geo/currencies/{code}/"): "geo_currencies_retrieve_2",
    ("GET", "/api/v1/geo/markets/{code}/"): "geo_markets_retrieve_2",
    ("GET", "/api/v1/jobs/student/applications/{application_id}/"): "jobs_student_applications_retrieve_2",
    ("GET", "/api/v1/jobs/{job_id}/"): "jobs_retrieve_2",
    ("GET", "/api/v1/learning/{code}/study/academic/desk/{id}/"): "learning_study_academic_desk_retrieve_2",
    ("GET", "/api/v1/learning/{code}/study/academic/library/{id}/"): "learning_study_academic_library_retrieve_2",
    ("GET", "/api/v1/learning/{code}/study/attempts/{id}/"): "learning_study_attempts_retrieve_2",
    ("GET", "/api/v1/learning/{code}/teachers/{id}/"): "learning_teachers_retrieve_2",
    ("GET", "/api/v1/organizations/{organization_id}/"): "organizations_retrieve_2",
    ("GET", "/api/v1/organizations/{organization_id}/enterprise/cohorts/{cohort_id}/"): "organizations_enterprise_cohorts_retrieve_2",
    ("GET", "/api/v1/organizations/{organization_id}/enterprise/departments/{department_id}/"): "organizations_enterprise_departments_retrieve_2",
    ("GET", "/api/v1/organizations/{organization_id}/enterprise/teams/{team_id}/"): "organizations_enterprise_teams_retrieve_2",
    ("GET", "/api/v1/platform/verification/{request_id}/"): "platform_verification_retrieve_2",
    ("GET", "/api/v1/staff/invitations/{id}/{action}/"): "staff_invitations_retrieve_2",
    ("GET", "/api/v1/tracks/{slug}/"): "tracks_retrieve_2",
    ("GET", "/api/v1/verification/staff/queue/{request_id}/"): "verification_staff_queue_retrieve_2",
    ("POST", "/api/v1/english/lessons/{id}/classroom/{lease_id}/{operation}/"): "english_lessons_classroom_create_2",
    ("POST", "/api/v1/english/reviews/forms/{id}/"): "english_reviews_forms_create_2",
    ("POST", "/api/v1/english/study/academic/desk/{id}/"): "english_study_academic_desk_create_2",
    ("POST", "/api/v1/english/study/professions/manage/{id}/"): "english_study_professions_manage_create_2",
    ("POST", "/api/v1/learning/{code}/study/academic/desk/{id}/"): "learning_study_academic_desk_create_2",
    ("POST", "/api/v1/notifications/unsubscribe/{token}/"): "notifications_unsubscribe_create_2",
    ("POST", "/api/v1/staff/invitations/{id}/{action}/"): "staff_invitations_create_2",
}


def _body(required="", **fields):
    obj = {"type": "object", "properties": {
        key: {"type": value} if isinstance(value, str) else value
        for key, value in fields.items()
    }}
    if required:
        obj["required"] = required.split()
    return obj


PREFERENCE = _body("category", category="string", email_enabled="boolean", in_app_enabled="boolean")
INPUTS = {
    "signed_event": {
        "description": "Unmodified provider event. The original signed bytes and Stripe-Signature are required.",
        **_body("type data", type="string", data=_body("object", object="object")),
    },
    "profile": _body(full_name="string", profile_headline="string", profile_bio="string",
                     profile_location="string", linkedin_url="string", github_url="string",
                     is_public_profile="boolean"),
    "privacy": _body(public_profile="boolean", recruiter_resume_visibility="boolean",
                     recruiter_portfolio_visibility="boolean", open_to_work="boolean",
                     allow_recruiter_contact="boolean", allow_analytics="boolean", allow_ai_analysis="boolean"),
    "feature": _body("input_text", input_text={"type": "string", "maxLength": 12000},
                     organization_id="string", conversation_id="string", variables="object",
                     locale="string", provider_type="string", model_name="string"),
    "stream": _body(stream="boolean"),
    "empty": {"type": "object", "maxProperties": 0},
    "primary": _body("is_primary", is_primary={"type": "boolean", "enum": [True]}),
    "seen": _body("seen", seen={"type": "integer", "minimum": 1, "maximum": 2147483647}),
    "lease": _body(action={"type": "string", "enum": ["start", "stop"]}),
    "workspace": _body("action version", action="string", version="integer", page="integer",
                       title="string", confirm="boolean", background="string", board="boolean",
                       notes="boolean", order={"type": "array", "items": {"type": "integer"}}),
    "attachment": _body("file client_id", file={"type": "string", "format": "binary"},
                        client_id={"type": "string", "format": "uuid"}, kind="string"),
    "reason": _body(reason="string", internal_notes="string", reviewer_notes="string"),
    "tutor": _body("lesson_id question", lesson_id="string", question={"type": "string", "maxLength": 1000}),
    "approve": _body(review_notes="string", is_certificate_eligible="boolean"),
    "questions": _body("questions", questions={"type": "array", "items": {"type": "object"}}),
    "github": _body(project_id="string"),
    "thread": _body("title body", title="string", body="string"),
    "reply": _body("body", body="string"),
    "upload_confirm": _body("s3_key", s3_key="string", file_size_bytes="integer"),
    "currency": _body("currency", currency="string"),
    "notebook": _body("challenge", challenge="string", generation="integer", page="integer"),
    "exchange": _body("from_currency to_currency rate", from_currency="string", to_currency="string",
                      rate={"oneOf": [{"type": "number"}, {"type": "string"}]}),
    "preferences": {"anyOf": [PREFERENCE, _body("preferences", preferences={
        "anyOf": [PREFERENCE, {"type": "array", "items": PREFERENCE}],
    })]},
    "unsubscribe": _body(category="string", all_marketing="boolean"),
    "resubscribe": _body(category="string"),
}


class ContractSchema(AutoSchema):
    def get_serializer_name(self, serializer, direction):
        cls = type(serializer)
        distinct = {
            ("apps.community.views", "CourseReviewSerializer"): "CommunityCourseReviewSerializer",
            ("apps.profiles.english_chat", "Mark"): "ChatReadMarker",
            ("apps.profiles.lesson_extensions", "Decision"): "LessonExtensionDecision",
            ("apps.profiles.lesson_reports", "Skill"): "ReportSkill",
            ("apps.assessments.english_placement", "Submit"): "PlacementSubmission",
            ("apps.profiles.english_offers", "Decision"): "OfferDecision",
            ("apps.profiles.academics", "Create"): "AcademicCreation",
            ("apps.profiles.teacher_ratings", "DecisionInput"): "RatingDecision",
            ("apps.users.staff_views", "Department"): "StaffDepartment",
            ("apps.users.staff_views", "Decision"): "StaffDecision",
        }
        return distinct.get((cls.__module__, cls.__name__)) or super().get_serializer_name(serializer, direction)

    def _contract(self):
        from .operation_contracts import CONTRACTS
        cls = type(self.view)
        return CONTRACTS.get(cls.__module__, {}).get(f"{self.method} {cls.__name__}")

    def get_override_parameters(self):
        from drf_spectacular.utils import OpenApiParameter
        params = super().get_override_parameters()
        if self._contract() and self._contract()[0] == "@signed_event":
            return [*params, OpenApiParameter("Stripe-Signature", str, OpenApiParameter.HEADER, required=True)]
        return params

    def _serializer_ref(self, name, direction):
        if name.startswith("@"):
            return INPUTS[name[1:]]
        from importlib import import_module
        from operator import attrgetter

        module = import_module(type(self.view).__module__)
        serializer = attrgetter(name)(module)()
        serializer.partial = direction == "request" and self.method == "PATCH"
        return self.resolve_serializer(serializer, direction).ref

    def get_request_serializer(self):
        contract = self._contract()
        if contract is None:
            return super().get_request_serializer()
        name, _ = contract
        if not name:
            return None
        if name == "@attachment":
            return {"multipart/form-data": INPUTS["attachment"]}
        if name == "@activities":
            # The view dispatches on action and validates the remaining payload.
            groups = {
                "Create": ["create"], "Edit": ["edit"], "Submit": ["submit"], "Feedback": ["feedback"],
                "Target": ["up", "down", "start", "end", "share_feedback", "release"],
            }
            return {"application/json": {"oneOf": [
                {"allOf": [_body("action", action={"type": "string", "enum": actions}),
                           self._serializer_ref(choice, "request")]}
                for choice, actions in groups.items()
            ]}}
        if name.startswith("@"):
            return {"application/json": INPUTS[name[1:]]}
        if "|" in name:
            return {"application/json": {"anyOf": [
                self._serializer_ref(choice, "request") for choice in name.split("|")
            ]}}
        from importlib import import_module
        from operator import attrgetter

        if name.startswith("apps."):
            from django.utils.module_loading import import_string
            return import_string(name)
        return attrgetter(name)(import_module(type(self.view).__module__))

    def _projection(self, name):
        if "|" in name:
            return {"anyOf": [self._projection(option) for option in name.split("|")]}
        if name.startswith("fields:"):
            keys = name[7:].split(",")
            return {"type": "object", "properties": {key: {} for key in keys}}
        if name.startswith("[]"):
            item = self._serializer_ref(name[2:], "response") if name[2:] else {"type": "object"}
            return {"type": "array", "items": item}
        return self._serializer_ref(name, "response")

    def get_response_serializers(self):
        contract = self._contract()
        if contract is None:
            return super().get_response_serializers()
        responses = {}
        for code, name in contract[1].items():
            name, *extras = name.split("+")
            for ext in extras:
                mime = {
                    "csv": "text/csv", "sse": "text/event-stream", "wav": "audio/wav",
                    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                }[ext]
                responses[code, mime] = {"type": "string"} if ext == "sse" else {"type": "string", "format": "binary"}
            if name == "-":
                responses[code] = None
            elif "/" in name:
                field = {"type": "string"}
                if name != "text/event-stream":
                    field["format"] = "binary"
                responses[code, name] = field
            else:
                responses[code, "application/json"] = {
                    "type": "object",
                    "required": ["success", "data", "errors", "meta"],
                    "properties": {
                        "success": {"type": "boolean"},
                        "data": self._projection(name),
                        "errors": {"type": "object"},
                        "meta": {"type": "object"},
                    },
                }
        return responses

    def get_operation_id(self):
        return STABLE_IDS.get((self.method, self.path)) or super().get_operation_id()
