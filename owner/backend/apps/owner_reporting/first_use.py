"""Single attended worker. Unmounted; never issue an authorization or write a seat here."""
from dataclasses import asdict, dataclass
import re
import secrets
import time

from . import proofs, runtime
from .first_pair import FirstPair, require

AUTHORITY = "/run/tcareer-owner-first-use"
ORIGIN = "https://tcareerjobs.com"


@dataclass(frozen=True, repr=False)
class Target:
    """Provision separately from the browser and database. Public policy inputs only."""
    release: str
    installation: str
    epoch: str
    owner_id: int
    repository_id: int
    client_id: str
    gmail: str
    deployment_key: bytes
    receipt_key: bytes
    valid_until: int

    def fields(self):
        fields = asdict(self)
        del fields["release"]
        return dict(fields, origin=ORIGIN, deployment_key=self.deployment_key.hex(),
                    receipt_key=self.receipt_key.hex())

    @property
    def reference(self):
        return proofs.fingerprint(proofs.AUDIENCE, "first-use-v1", self.release, self.fields())


class Registration:
    """One instance per admitted browser, on one synchronous private worker."""

    def __init__(self, target, ticket):
        require(type(target) is Target and re.fullmatch("[0-9a-f]{40}", target.release))
        require(re.fullmatch("[a-zA-Z0-9_-]{20}", target.client_id))
        require(type(ticket) is str and re.fullmatch("[a-f0-9]{64}", ticket))
        self.target = target
        self.binding = proofs.fingerprint("first-use-browser-v1", target.reference, ticket)
        self.csrf = secrets.token_hex(32)
        self.step = 0
        self.candidate = None
        self.closed = False
        self.pair = FirstPair(proofs.server(), self.observe)

    def observe(self):
        state = runtime.read_snapshot(AUTHORITY)
        now = int(time.time())
        require(not self.closed and type(state) is dict and set(state) == {
            "purpose", "target", "binding", "checked", "until", "hold"})
        require(state["hold"] is False and state["purpose"] == "first-use"
                and state["target"] == self.target.reference and state["binding"] == self.binding)
        require(type(state["checked"]) is int and type(state["until"]) is int
                and 0 <= now - state["checked"] < 30
                and now < state["until"] <= min(state["checked"] + 600, self.target.valid_until))
        return bytes.fromhex(proofs.fingerprint(self.binding, state["until"]))

    def check(self, ticket):
        require(isinstance(ticket, str) and secrets.compare_digest(
            self.binding, proofs.fingerprint("first-use-browser-v1", self.target.reference, ticket)))
        require(self.observe() == self.pair.binding)

    def close(self):
        self.closed = True
        self.pair.close()
        self.candidate = None

    def exchange(self, ticket, csrf, action, body):
        # No browser input can select the account, GitHub client, keys, release or destination.
        self.check(ticket)
        require(isinstance(csrf, str) and csrf.isascii() and secrets.compare_digest(csrf, self.csrf))
        try:
            require(type(body) is dict and type(body.get("step")) is int and body["step"] == self.step)
            if action == "cancel" and set(body) == {"step"}:
                self.close()
                return {"cancelled": True}
            require(self.step < 4)
            if action == "begin" and set(body) == {"step"}:
                return dict(step=self.step, publicKey=dict(self.pair.begin()))
            require(action == "finish" and set(body) == {"step", "credential"}
                    and type(body["credential"]) is dict)
            self.pair.finish(body["credential"])
            self.step += 1
            if self.step == 4:
                values = dict(self.target.fields(), credentials=[item.hex() for item in self.pair.take()])
                self.candidate = runtime.policy_from(values, self.target.client_id.encode("ascii"))
                self.check(ticket)
            return dict(step=self.step, complete=self.step == 4, session=False, delivery=False)
        except Exception:
            self.close()
            raise

    def take_candidate(self):
        # Supervisor-only handoff. Never return this value or accept a policy through HTTP.
        try:
            require(self.observe() == self.pair.binding and self.step == 4 and self.candidate is not None)
            self.candidate.validate()
            return self.candidate
        finally:
            self.close()


def held_inputs(target, candidate, expected_pin):
    """Prepare the enrollment startup document. Never auto-promote it to enabled."""
    require(type(candidate) is proofs.Policy and type(target) is Target)
    require(type(expected_pin) is str and secrets.compare_digest(candidate.pin, expected_pin))
    fields = dict(target.fields(), credentials=[item.hex() for item in candidate.credentials])
    restored = runtime.policy_from(fields, target.client_id.encode("ascii"))
    require(secrets.compare_digest(restored.pin, expected_pin))
    return dict(release=target.release, pin=expected_pin, policy=fields,
                secret_key=secrets.token_hex(32), enabled=False, hold=True)
