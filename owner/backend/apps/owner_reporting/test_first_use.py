"""Isolated synthetic first use through the existing owner enrollment transaction."""
from dataclasses import replace
from io import BytesIO
import json
import secrets
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fido2.webauthn import (AttestationObject, AuthenticationResponse, AuthenticatorAssertionResponse,
                            AuthenticatorAttestationResponse, AuthenticatorData, CollectedClientData,
                            RegistrationResponse)
import pytest

from apps.owner_reporting import enrollment_startup, proofs, runtime
from apps.owner_reporting.first_use import AUTHORITY, ORIGIN, Target, held_inputs
from apps.owner_reporting.first_use_http import Page, PATH, TYPES
from apps.owner_reporting.models import Decision, Seat
from apps.owner_reporting.test_enrollment import advance, browser, CALLBACK, finish  # noqa: F401
from apps.owner_reporting.test_service import lab  # noqa: F401


@pytest.fixture
def registration(lab, monkeypatch, tmp_path):
    p = lab.policy
    target = Target("4"*40, p.installation, p.epoch, p.owner_id, p.repository_id, p.client_id,
                    p.gmail, p.deployment_key, p.receipt_key, p.valid_until)
    ticket = secrets.token_hex(32)
    now = int(time.time())
    state = dict(purpose="first-use", target=target.reference, checked=now, until=now+550, hold=False,
                 binding=proofs.fingerprint("first-use-browser-v1", target.reference, ticket))

    def read(location):
        assert location == AUTHORITY
        return state.copy()

    monkeypatch.setattr(runtime, "read_snapshot", read)
    for name in TYPES:
        (tmp_path / name).write_bytes(b"fixture")
    (tmp_path / "index.html").write_bytes(b"<head></head>")
    page = Page(target, ticket, tmp_path)

    def request(action="", data=None, status=200, **extra):
        raw = json.dumps(data).encode() if data else b""
        env = {"wsgi.input": BytesIO(raw), "wsgi.multithread": False, "wsgi.multiprocess": False,
               "PATH_INFO": PATH + ("/" + action if action else ""), "CONTENT_LENGTH": str(len(raw)),
               "HTTP_HOST": "tcareerjobs.com", "HTTP_X_FORWARDED_PROTO": "https", "HTTP_ORIGIN": ORIGIN,
               "HTTP_COOKIE": "__Host-pair=" + ticket, "HTTP_X_CSRFTOKEN": page.registration.csrf,
               "REQUEST_METHOD": "POST" if action else "GET", "CONTENT_TYPE": "application/json"}
        result = []
        body, = page({**env, **extra}, lambda code, h: result.append((int(code[:3]), dict(h))))
        assert result[0][0] == status and result[0][1]["Cache-Control"] == "no-store"
        if action:
            return json.loads(body)
        return body

    assert page.registration.csrf.encode() in request()
    request(status=403)
    return target, state, request, page


def register(lab, request):
    for i, device in enumerate(lab.policy.devices):
        for step in (2*i, 2*i+1):
            options = request("begin", dict(step=step))["publicKey"]
            creating = step % 2 == 0
            client = CollectedClientData.create("webauthn.create" if creating else "webauthn.get",
                                                options["challenge"], ORIGIN)
            rp = proofs.server().rp.id_hash
            if creating:
                auth = AuthenticatorData.create(rp, 69, 0, device)
                reply = RegistrationResponse(raw_id=device.credential_id, response=AuthenticatorAttestationResponse(
                    client_data=client, attestation_object=AttestationObject.create("none", auth, {})))
            else:
                auth = AuthenticatorData.create(rp, 5, 0)
                signature = lab.devices[i].sign(auth + client.hash, ec.ECDSA(hashes.SHA256()))
                reply = AuthenticationResponse(raw_id=device.credential_id, response=AuthenticatorAssertionResponse(
                    client_data=client, authenticator_data=auth, signature=signature))
            assert request("finish", dict(step=step, credential=dict(reply))) == dict(
                step=step+1, complete=step == 3, session=False, delivery=False)


@pytest.mark.django_db(transaction=True)
def test_pair_to_enrollment(registration, browser, lab, settings, mailoutbox):
    target, _, request, page = registration
    register(lab, request)
    policy = page.take_candidate()
    with pytest.raises(PermissionError):
        page.take_candidate()
    with pytest.raises(PermissionError):
        held_inputs(replace(target, repository_id=777), policy, lab.policy.pin)
    doc = held_inputs(target, policy, lab.policy.pin)
    with pytest.raises(ValueError):
        enrollment_startup.configuration(json.dumps(doc).encode())
    assert not Decision.objects.exists() and not Seat.objects.get().activated
    # The separate test admission created a dormant seat with an independent expected pin.
    settings.OWNER_REPORTING_POLICY = runtime.policy_from(doc["policy"], target.client_id.encode())
    reference, query = advance(browser, lab)
    assert browser.get(CALLBACK, query, secure=True).status_code == 200
    assert finish(browser, reference).json() == dict(enrolled=True, signed_in=False, delivery=False)
    assert Decision.objects.get().transaction == reference and not mailoutbox


@pytest.mark.parametrize("field,value", [
    ("hold", True), ("checked", 0), ("until", 0), ("target", "a"*64),
    ("binding", "b"*64), ("purpose", "reporting"),
])
@pytest.mark.django_db
def test_authority_change(registration, field, value):
    _, state, request, _ = registration
    state[field] = value
    request("begin", dict(step=0), 403)
    assert not Decision.objects.exists()


@pytest.mark.django_db
def test_denials_and_cancel(registration):
    _, _, request, page = registration
    for change in (dict(HTTP_ORIGIN="https://other.invalid"), dict(HTTP_COOKIE=""),
                   dict(HTTP_X_CSRFTOKEN=""), dict(QUERY_STRING="email=other")):
        request("begin", dict(step=0), 403, **change)
    request("begin", dict(step=0))
    assert request("cancel", dict(step=0)) == {"cancelled": True}
    request("begin", dict(step=0), 403)
    with pytest.raises(PermissionError):
        page.take_candidate()
