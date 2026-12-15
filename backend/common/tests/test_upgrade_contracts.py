"""Release-only checks. No live provider, login, real user or infrastructure access."""
import pytest
from django.urls import reverse
from drf_spectacular.generators import SchemaGenerator

from common.openapi import STABLE_IDS


@pytest.mark.django_db
@pytest.mark.parametrize("name", ["app_launch", "idp_launch"])
def test_no_new_social_launch_routes_enabled(client, name):
    url = reverse("social:" + name, kwargs={"backend":"google-oauth2"})
    assert client.get(url).status_code == 404


@pytest.mark.django_db
def test_auth_scheme_and_stable_operation_ids():
    spec = SchemaGenerator().get_schema(public=True)
    paths = spec["paths"]
    assert {"jwtAuth": []} in paths["/api/v1/auth/me/"]["get"]["security"]
    assert spec["components"]["securitySchemes"]["jwtAuth"]["scheme"] == "bearer"
    ids = [op["operationId"] for methods in paths.values() for op in methods.values()]
    assert len(ids) == len(set(ids))
    for (verb, route), expected in STABLE_IDS.items():
        assert paths[route][verb.lower()]["operationId"] == expected


@pytest.mark.django_db
def test_documented_operation_contracts_resolve():
    from common.operation_contracts import CONTRACTS
    from rest_framework.permissions import AllowAny
    from apps.users.session_security import SessionAuthentication

    generator = SchemaGenerator()
    spec = generator.get_schema(public=True)
    pending = {(module, action) for module, entries in CONTRACTS.items() for action in entries}
    for path, _, method, view in generator._get_paths_and_endpoints():
        cls = type(view)
        action = f"{method} {cls.__name__}"
        contract = CONTRACTS.get(cls.__module__, {}).get(action)
        if contract is None:
            continue
        pending.discard((cls.__module__, action))
        operation = spec["paths"][path][method.lower()]
        if contract[0]:
            assert operation["requestBody"]["content"], path
            assert "unspecified request body" not in str(operation["requestBody"])
        if (view.permission_classes and AllowAny not in view.permission_classes
                and SessionAuthentication in view.authentication_classes):
            assert {"jwtAuth": []} in operation["security"], path
            assert {} not in operation["security"], path
        for code in contract[1]:
            response = operation["responses"][str(code)]
            if code == 204:
                assert "content" not in response, path
            elif 200 <= code < 300:
                assert response["content"], path
    assert not pending
    paths = spec["paths"]
    lesson = "/api/v1/english/lessons/{id}/"
    files = paths[lesson+"materials/{room_id}/files/{file_id}/"]["get"]["responses"]
    assert "video/*" in files["206"]["content"] and "content" not in files["416"]
    chat = paths[lesson+"classroom/{lease_id}/chat/uploads/"]["post"]["requestBody"]
    assert chat["content"]["multipart/form-data"]["schema"]["properties"]["file"]["format"] == "binary"
    assert "application/pdf" in paths["/api/v1/certificates/language/pdf/{id}/"]["get"]["responses"]["200"]["content"]
    assert "text/event-stream" in paths["/api/v1/ai/ask/"]["post"]["responses"]["200"]["content"]
    start = str(paths["/api/v1/assessments/{course_id}/start/"]["post"]["responses"])
    assert "start_id" in start and "questions" in start
    assert "correct_answer" not in start and "QuizQuestionAdmin" not in start
