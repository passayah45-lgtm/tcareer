"""Review-only external rollback seal for the isolated first-contact witness.

The fixed repository and root release are independently provisioned, not
selected by the recovery request. Only opaque digests cross the boundary.
No repository creation, deletion, visibility change or policy changes.
"""
from dataclasses import asdict, dataclass
import hashlib
import http.client
import json
import re
import ssl
import time


class SealUnavailable(Exception):
    pass


class TransportFailure(SealUnavailable):
    """Safe classification only. Never carry a response body, header or URL."""

    def __init__(self, code):
        super().__init__("GitHub checkpoint request failed")
        self.code = code


def check(condition):
    if not condition:
        raise SealUnavailable("External checkpoint unavailable")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def valid_id(number):
    return type(number) is int and number > 0


class GitHub:
    """Fixed HTTPS destinations, no redirects, ambient tokens or retries."""

    def __init__(self, token=None):
        self._token = token

    def request(self, method, path, payload=None, *, upload=False):
        check(method == "GET" or (method in ("POST", "PATCH") and self._token))
        check(path.startswith("/repos/") and ".." not in path and "//" not in path)
        headers = {"User-Agent": "T-Career-Release-Check",
                   "Accept": "application/vnd.github+json", "Cache-Control": "no-cache",
                   "X-GitHub-Api-Version": "2022-11-28"}
        if self._token:
            headers["Authorization"] = "Bearer " + self._token
        if payload is not None:
            headers["Content-Type"] = "application/octet-stream" if upload else "application/json"
        connection = http.client.HTTPSConnection(
            "uploads.github.com" if upload else "api.github.com", timeout=5)
        try:
            connection.request(method, path, body=payload, headers=headers)
            response = connection.getresponse()
            if response.status != (201 if method == "POST" else 200):
                raise TransportFailure(f"HTTP_{int(response.status)}")
            data = response.read(1024*1024 + 1)
            check(len(data) <= 1024*1024)
            result = json.loads(data)
            check(type(result) is dict or (method == "GET" and type(result) is list))
            return result
        except TransportFailure:
            raise
        except TimeoutError:
            raise TransportFailure("TIMEOUT") from None
        except ssl.SSLError:
            raise TransportFailure("TLS") from None
        except (OSError, http.client.HTTPException):
            raise TransportFailure("NETWORK") from None
        except Exception:
            raise TransportFailure("INVALID_RESPONSE") from None
        finally:
            connection.close()


@dataclass(frozen=True)
class ReleasePin:
    repository: str
    repository_id: int
    owner_id: int
    private: bool
    tag: str
    release_id: int
    commit: str
    asset_name: str
    asset_digest: str

    def __post_init__(self):
        check(re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_-]+", self.repository))
        check(all(valid_id(n) for n in (self.repository_id, self.owner_id, self.release_id)))
        check(type(self.private) is bool and re.fullmatch("[0-9a-f]{40}", self.commit))
        check(re.fullmatch("[0-9a-f]{64}", self.asset_digest))
        for name in (self.tag, self.asset_name):
            check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}", name) and ".." not in name)

    @property
    def path(self):
        return "/repos/" + self.repository

    def verify(self, api):
        repo = api.request("GET", self.path)
        check(repo["full_name"] == self.repository and repo["private"] is self.private)
        check(repo["archived"] is False and repo["disabled"] is False and repo["fork"] is False)
        check(valid_id(repo["id"]) and repo["id"] == self.repository_id)
        check(valid_id(repo["owner"]["id"]) and repo["owner"]["id"] == self.owner_id)
        return self.verify_release(api, self.tag, self.release_id, self.asset_name, self.asset_digest)

    def verify_release(self, api, tag, release_id, name, expected):
        release = api.request("GET", self.path + "/releases/tags/" + tag)
        check(release["immutable"] is True and release["draft"] is False)
        check(release["tag_name"] == tag and release["published_at"])
        check(valid_id(release["id"]) and release["id"] == release_id)
        assets = release["assets"]
        check(len(assets) == 1 and assets[0]["name"] == name and assets[0]["state"] == "uploaded"
              and assets[0]["digest"] == "sha256:" + expected)
        ref = api.request("GET", self.path + "/git/ref/tags/" + tag)
        check(ref["ref"] == "refs/tags/" + tag)
        obj = ref["object"]
        if obj["type"] == "tag":
            check(re.fullmatch("[0-9a-f]{40}", obj["sha"]))
            annotated = api.request("GET", self.path + "/git/tags/" + obj["sha"])
            check(annotated["sha"] == obj["sha"] and annotated["tag"] == tag)
            obj = annotated["object"]
        check(obj["type"] == "commit" and obj["sha"] == self.commit)
        return release


def check_private_setup(api, repository, repository_id, owner_id):
    """Read-only prerequisite check before any receipt is written."""
    check(re.fullmatch(r"[A-Za-z0-9_-]+/tcareer-recovery-checkpoints", repository))
    check(valid_id(repository_id) and repository_id != 1298468496 and valid_id(owner_id))
    prefix = "/repos/" + repository
    repo = api.request("GET", prefix)
    check(repo["full_name"] == repository and repo["private"] is True)
    check(repo["visibility"] == "private" and repo["owner"]["id"] == owner_id)
    check(repo["id"] == repository_id and valid_id(repo["id"]) and valid_id(repo["owner"]["id"]))
    check(repo["fork"] is False and repo["disabled"] is False and repo["archived"] is False)
    check(api.request("GET", prefix + "/immutable-releases")["enabled"] is True)
    # No release-triggered workflows or hosted minutes on the checkpoint repository.
    check(api.request("GET", prefix + "/actions/permissions")["enabled"] is False)


class PrivateSeals:
    """A dedicated private release repository, one namespace for the entire installation.

    Never derive the slot name from a case, a nonce or a restored local database.
    The fixed root release pins the custody software and reviewed configuration.
    """

    asset = "checkpoint.sha256"

    def __init__(self, api, root):
        check(isinstance(root, ReleasePin) and root.private is True and root.repository_id != 1298468496)
        check(root.repository.endswith("/tcareer-recovery-checkpoints"))
        check(root.tag == "custody-root-v1")
        self.api, self.root = api, root
        self.identity = sha(encode(asdict(root)))

    @staticmethod
    def tag(seq):
        check(valid_id(seq) and seq <= 2**63-1)
        return f"custody-v1-{seq:019d}"

    def verify_slot(self, seq, number, fingerprint):
        check(valid_id(number) and re.fullmatch("[0-9a-f]{64}", fingerprint))
        release = self.root.verify_release(self.api, self.tag(seq), number, self.asset, sha(fingerprint.encode()))
        check(release["assets"][0]["size"] == 64)

    def confirm(self, seq, number, fingerprint):
        self.root.verify(self.api)
        self.verify_slot(seq, number, fingerprint)
        return True

    def reserve(self, seq, fingerprint, previous, deadline):
        # Never infer that a 404 means an unused slot. Only a newly published,
        # independently re-read immutable release counts. No delete or overwrite.
        check(re.fullmatch("[0-9a-f]{64}", fingerprint))
        check((seq == 1) == (previous is None))
        tag = self.tag(seq)
        if previous is not None:
            check_private_setup(self.api, self.root.repository, self.root.repository_id, self.root.owner_id)
            self.root.verify(self.api)
            self.verify_slot(seq-1, *previous)
        check(time.time() < deadline)
        number = _publish_fingerprint(self.api, self.root, tag, fingerprint, deadline)
        self.confirm(seq, number, fingerprint)
        check(time.time() < deadline)
        return number


def _publish_fingerprint(api, root, tag, fingerprint, deadline):
    """Single attempt. A missing response requires reconciliation, never an overwrite."""
    check(root.private is True and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", tag))
    if isinstance(root, ReleasePin):
        check(root.tag == "custody-root-v1" and re.fullmatch(r"custody-v1-[0-9]{19}", tag))
    else:
        check(tag == "checkpoint-test-uploader-v1" and root.tag == "checkpoint-test-v1")
    check(re.fullmatch("[0-9a-f]{64}", fingerprint))
    prefix = root.path + "/releases"
    name = PrivateSeals.asset
    data = fingerprint.encode("ascii")

    def guard():
        check_private_setup(api, root.repository, root.repository_id, root.owner_id)
        root.verify(api)
        check(time.time() < deadline)

    def valid_draft(row):
        check(row["id"] == number and row["draft"] is True and row["prerelease"] is True)
        check(row["tag_name"] == tag and row["target_commitish"] == root.commit)
        check(not row.get("body") and not row.get("name"))

    guard()
    draft = api.request("POST", prefix, encode({
        "tag_name": tag, "target_commitish": root.commit,
        "draft": True, "prerelease": True, "make_latest": "false",
    }))
    number = draft["id"]
    check(valid_id(number))
    valid_draft(draft)
    check(draft["assets"] == [] and time.time() < deadline)
    resource = prefix + "/" + str(number)
    asset = api.request("POST", resource + "/assets?name=" + name, data, upload=True)
    check(valid_id(asset["id"]) and asset["name"] == name and asset["state"] == "uploaded"
          and asset["size"] == len(data) and asset["digest"] == "sha256:" + sha(data))
    guard()
    # Re-read the draft: never seal an unexpected attachment or changed target.
    staged = api.request("GET", resource)
    valid_draft(staged)
    check(len(staged["assets"]) == 1)
    check(all(staged["assets"][0][key] == asset[key] for key in ("id", "name", "size", "state", "digest")))
    check(time.time() < deadline)
    published = api.request("PATCH", resource, encode({"draft": False, "make_latest": "false"}))
    check(published["immutable"] is True and published["id"] == number and published["draft"] is False)
    check(published["tag_name"] == tag and published["prerelease"] is True and len(published["assets"]) == 1)
    check(published["assets"][0]["id"] == asset["id"] and time.time() < deadline)
    return number
