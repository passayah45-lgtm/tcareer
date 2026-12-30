"""Unmounted owner endpoints. Require distinct admission gates and a private cache."""
from dataclasses import asdict
from functools import wraps
import json
import re
import secrets

from django.conf import settings
from django.core.cache import caches
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token, rotate_token
from django.urls import path
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables

from . import runtime, service
from .proofs import ROLES, active_policy, authorization_url, fingerprint, github_secret, require


def endpoint(method, *, reporting=False, pairing=False):
    def decorate(view):
        @transaction.non_atomic_requests
        @sensitive_post_parameters()
        @csrf_protect
        @wraps(view)
        def checked(request):
            try:
                policy = active_policy()
                require(request.method == method and request.is_secure()
                        and "https://" + request.get_host() == policy.origin)
                require(settings.SESSION_ENGINE in ("django.contrib.sessions.backends.cache",
                                                     "django.contrib.sessions.backends.db")
                        and settings.SESSION_COOKIE_SECURE and settings.SESSION_COOKIE_HTTPONLY
                        and settings.SESSION_COOKIE_SAMESITE == "Lax" and settings.CSRF_COOKIE_SECURE
                        and (pairing or request.session.session_key))
                if method == "POST":
                    require(not request.GET and request.headers.get("Origin") == policy.origin)
                name = "OWNER_REPORTING_ADMISSION" if reporting else "OWNER_ENROLLMENT_ADMISSION"
                gate = getattr(settings, "OWNER_PAIRING_ADMISSION" if pairing else name, None)
                require(callable(gate) and gate(request, policy.pin) is True)
                result = view(request, policy)
            except (PermissionDenied, ValueError, TypeError, KeyError, OverflowError):
                result = JsonResponse({"error": "Owner operation unavailable."}, status=403)
            result["Cache-Control"] = "no-store"
            result.setdefault("Referrer-Policy", "no-referrer")
            result["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
            return result
        return checked
    return decorate


def payload(request, *fields):
    require(request.content_type == "application/json" and not request.FILES
            and 0 < int(request.META.get("CONTENT_LENGTH", "0")) <= 32768)
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs))
        return obj

    body = json.loads(request.body, object_pairs_hook=unique)
    require(type(body) is dict and set(body) == set(fields))
    return body


def cache_key(request, phase):
    return "owner-v1:" + fingerprint(request.session.session_key, phase)


def save(request, phase, data):
    remaining = 120 - (int(timezone.now().timestamp()) - data["intent"]["started"])
    require(0 < remaining <= 120)
    require(caches["owner_enrollment"].add(cache_key(request, phase), data, timeout=remaining))


def take(request, phase, policy, operation="enroll"):
    # Only a successful atomic delete may consume the private server-side state.
    store = caches["owner_enrollment"]
    key = cache_key(request, phase)
    data = store.get(key)
    require(data and store.delete(key))
    intent = service.Ceremony(**data["intent"])
    require(intent.operation == operation and intent.policy == policy.pin)
    with transaction.atomic():
        seat = service._seat(policy)
        service._current(seat, intent)
        require(seat.pending == intent.challenge and bool(seat.activated) == (operation != "enroll"))
    return intent, data


@endpoint("GET", pairing=True)
def pairing_csrf(request, policy):
    require(not request.GET)
    return JsonResponse({"csrf": get_token(request)})


@endpoint("POST", pairing=True)
def pairing_request(request, policy):
    payload(request)
    require(not request.session.get(HANDLE))
    result = runtime.pair_browser(request.session, policy.pin)
    require(active_policy().pin == policy.pin)
    rotate_token(request)
    return JsonResponse(result)


@endpoint("POST")
def start(request, policy):
    payload(request)
    github_secret(policy)
    store = caches["owner_enrollment"]
    # One active ceremony per approved seat, including across browser sessions.
    require(store.add("owner-start:" + policy.pin, True, timeout=120))
    secret = secrets.token_hex(32)
    intent, options, _ = service.begin("enroll", secret)
    save(request, "devices", dict(intent=asdict(intent), secret=secret))
    return JsonResponse(dict(publicKey=dict(options)["publicKey"], ticket=intent.transcript,
                             reference=intent.challenge))


@endpoint("POST")
def devices(request, policy):
    github_secret(policy)
    data = payload(request, "assertions", "confirmation")
    require(isinstance(data["confirmation"], str) and re.fullmatch("[a-f0-9]{128}", data["confirmation"]))
    intent, private = take(request, "devices", policy)
    assertions = data["assertions"]
    require(type(assertions) is list and all(type(a) is dict for a in assertions))
    service.verify_local(policy, intent, assertions, bytes.fromhex(data["confirmation"]))
    private.update(data)
    save(request, "github", private)
    return JsonResponse({"authorization": authorization_url(policy, intent.nonce, intent.verifier)})


@endpoint("GET")
def callback(request, policy):
    # A GET cannot grant the seat. Do not put the code in the response or POST URL.
    query = request.GET
    require(set(query) == {"code", "state"} and all(len(query.getlist(k)) == 1 for k in query))
    require(re.fullmatch("[a-f0-9]{64}", query["state"]) and
            re.fullmatch("[a-zA-Z0-9._~-]{1,512}", query["code"]))
    intent, private = take(request, "github", policy)
    require(secrets.compare_digest(query["state"], intent.nonce))
    private.update(code=query["code"], state=query["state"])
    save(request, "confirm", private)
    # A no-referrer policy sends Origin: null on the form POST in Chrome.
    # Send only the origin, never the callback path, state or code.
    return HttpResponse(format_html(
        '<!doctype html><html lang="en"><title>T-Career owner reporting</title>'
        '<h1>Confirm owner reporting enrollment</h1><p>Registration counts and alert preferences only.</p>'
        '<p>Enrollment reference: <code>{}</code></p>'
        '<form method="post" action="/owner/enrollment/finish">'
        '<input type="hidden" name="csrfmiddlewaretoken" value="{}">'
        '<input type="hidden" name="reference" value="{}">'
        '<button type="submit">Confirm enrollment</button></form></html>',
        intent.challenge, get_token(request), intent.challenge),
        headers={"Referrer-Policy": "origin"})


@endpoint("POST")
def finish(request, policy):
    require(request.content_type == "application/x-www-form-urlencoded" and
            set(request.POST) == {"csrfmiddlewaretoken", "reference"} and
            all(len(request.POST.getlist(k)) == 1 for k in request.POST))
    intent, data = take(request, "confirm", policy)
    require(request.POST["reference"] == intent.challenge)
    service.complete(intent, data["secret"], data["assertions"], signature=bytes.fromhex(data["confirmation"]),
                     state=data["state"], code=data["code"])
    if "text/html" in request.headers.get("Accept", ""):
        return HttpResponse('<!doctype html><html lang="en"><title>T-Career</title>'
                            '<h1>Enrollment confirmed</h1><p>Reporting sign-in is separate. Alerts remain off.</p>'
                            '<a href="/owner/center">Return to Founder Control Center</a></html>')
    return JsonResponse({"enrolled": True, "signed_in": False, "delivery": False})


HANDLE = "owner_reporting_handle"
REPORT_ACTIONS = {"login", "mailbox"} | {f"{mode}:{role}" for role in ROLES for mode in ("on", "off")}


@endpoint("POST", reporting=True)
def reporting_start(request, policy):
    operation = payload(request, "operation")["operation"]
    require(operation in REPORT_ACTIONS)
    handle = None if operation == "login" else request.session.get(HANDLE)
    secret = secrets.token_hex(32)
    intent, options, _ = service.begin(operation, secret, handle=handle)
    require(intent.policy == policy.pin)
    save(request, "report:" + intent.challenge, dict(intent=asdict(intent), secret=secret))
    return JsonResponse(dict(operation=operation, reference=intent.challenge,
                             publicKey=dict(options)["publicKey"]))


@endpoint("POST", reporting=True)
def reporting_finish(request, policy):
    data = payload(request, "operation", "reference", "assertion", "receipt")
    operation, reference = data["operation"], data["reference"]
    require(operation in REPORT_ACTIONS and re.fullmatch("[a-f0-9]{64}", reference)
            and type(data["assertion"]) is dict)
    receipt = data["receipt"]
    if operation == "mailbox":
        require(getattr(settings, "OWNER_INBOX_VERIFIER", None) is None)
        require(re.fullmatch("[a-f0-9]{128}", receipt))
    else:
        require(receipt is None)
    intent, private = take(request, "report:" + reference, policy, operation)
    require(intent.challenge == reference)
    handle = None if operation == "login" else request.session.get(HANDLE)
    new_handle = service.complete(intent, private["secret"], [data["assertion"]], handle=handle,
                                  signature=bytes.fromhex(receipt) if receipt else None)
    if operation == "login":
        request.session.cycle_key()
        rotate_token(request)
        request.session[HANDLE] = new_handle
    return JsonResponse({"confirmed": operation})


def mailbox_state(request, policy, phase, reference):
    require(isinstance(reference, str) and re.fullmatch("[a-f0-9]{64}", reference))
    intent, private = take(request, phase + reference, policy, "mailbox")
    handle = request.session.get(HANDLE)
    require(intent.challenge == reference and intent.binding == fingerprint(private["secret"], handle))
    with transaction.atomic():
        seat = service._seat(active_policy())
        service._allowed(seat, "mailbox", handle)
        require(seat.pending == reference)
    return intent, private, handle


@sensitive_variables()
def relay_call(operation, *args):
    relay = getattr(settings, "OWNER_INBOX_VERIFIER", None)
    require(relay is not None)
    try:
        return getattr(relay, operation)(*args)
    except Exception:
        raise PermissionDenied("Inbox verification unavailable.") from None


@endpoint("POST", reporting=True)
def mailbox_send(request, policy):
    body = payload(request, "reference", "assertion")
    require(type(body["assertion"]) is dict)
    intent, private, _ = mailbox_state(request, policy, "report:", body["reference"])
    # Verify the passkey before contacting the pinned inbox. Recheck on consumption.
    private["assertions"] = [body["assertion"]]
    service.verify_passkeys(policy, intent, private["assertions"])
    require(active_policy().pin == policy.pin)
    require(relay_call("issue", policy.pin, intent.challenge, intent.started) is True)
    save(request, "mail:" + intent.challenge, private)
    return JsonResponse({"accepted": True})


@endpoint("POST", reporting=True)
@sensitive_variables()
def mailbox_confirm(request, policy):
    body = payload(request, "reference", "code")
    intent, private, handle = mailbox_state(request, policy, "mail:", body["reference"])
    require(isinstance(body["code"], str) and re.fullmatch("[0-9a-f]{16}", body["code"]))
    signature = relay_call("confirm", policy.pin, intent.challenge, body["code"])
    service.complete(intent, private["secret"], private["assertions"], handle=handle, signature=signature)
    return JsonResponse({"verified": True, "subscribed": False})


@endpoint("GET", reporting=True)
def reporting_dashboard(request, policy):
    require(not request.GET)
    return JsonResponse(service.dashboard(request.session.get(HANDLE)))


@endpoint("POST", reporting=True)
def reporting_logout(request, policy):
    payload(request)
    service.logout(request.session.get(HANDLE))
    request.session.flush()
    rotate_token(request)
    return JsonResponse({"signed_out": True})


# Loaded by the local tests only. No project URL registration.
urlpatterns = [
    path("owner/admission/csrf", pairing_csrf),
    path("owner/admission/request", pairing_request),
    path("owner/enrollment/start", start),
    path("owner/enrollment/devices", devices),
    path("owner/github/callback", callback),
    path("owner/enrollment/finish", finish),
    path("owner/reporting/start", reporting_start),
    path("owner/reporting/finish", reporting_finish),
    path("owner/reporting/mailbox/send", mailbox_send),
    path("owner/reporting/mailbox/confirm", mailbox_confirm),
    path("owner/reporting/dashboard", reporting_dashboard),
    path("owner/reporting/logout", reporting_logout),
]
