"""Private Unix upstream for a single externally admitted first-use registration."""
from pathlib import Path
import re
import json
from threading import Lock

from django.core.exceptions import PermissionDenied

from . import runtime
from .first_pair import require
from .first_use import ORIGIN, Registration

PATH = "/owner/first-pair"
TYPES = {"brand.png": "image/png", "geist.woff2": "font/woff2", "styles.css": "text/css",
         **{name + ".js": "text/javascript" for name in ("center", "react", "dom", "icons")}}


class Page:
    """No admission endpoint. Host provides a verified, read-only asset directory and ticket."""

    def __init__(self, target, ticket, directory):
        self.registration = Registration(target, ticket)
        self.lock = Lock()
        self.opened = False
        self.files = {}
        for name in ("index.html", *TYPES):
            path = Path(directory) / name
            require(path.is_file() and not path.is_symlink())
            self.files[name] = path.read_bytes()
        require(self.files["index.html"].count(b"</head>") == 1)

    def dispatch(self, env):
        require(env.get("wsgi.multithread") is False and env.get("wsgi.multiprocess") is False)
        require(env.get("HTTP_X_FORWARDED_PROTO") == "https" and "https://" + env["HTTP_HOST"] == ORIGIN)
        require(not env.get("QUERY_STRING") and not env.get("HTTP_AUTHORIZATION"))
        cookie = re.fullmatch(r"__Host-pair=([0-9a-f]{64})", env.get("HTTP_COOKIE", ""))
        require(cookie)
        ticket = cookie[1]
        self.registration.check(ticket)
        path = env["PATH_INFO"]
        if env["REQUEST_METHOD"] == "GET":
            require(not env.get("CONTENT_LENGTH") or env["CONTENT_LENGTH"] == "0")
            if path == PATH:
                require(not self.opened)
                self.opened = True
                meta = f'<meta name="pair-csrf" content="{self.registration.csrf}"></head>'
                return "text/html", self.files["index.html"].replace(b"</head>", meta.encode())
            name = path.removeprefix(PATH + "/assets/")
            require(self.opened and name != path and name in TYPES)
            return TYPES[name], self.files[name]
        require(self.opened and env["REQUEST_METHOD"] == "POST" and env.get("HTTP_ORIGIN") == ORIGIN
                and env.get("CONTENT_TYPE") == "application/json")
        require(path in {PATH + "/" + action for action in ("begin", "finish", "cancel")})
        size = int(env["CONTENT_LENGTH"])
        require(0 < size <= 32768)
        raw = env["wsgi.input"].read(size)
        require(len(raw) == size)
        result = self.registration.exchange(ticket, env["HTTP_X_CSRFTOKEN"], path.split("/")[-1],
                                            runtime.document(raw))
        return "application/json", json.dumps(result).encode("ascii")

    def __call__(self, env, start_response):
        try:
            with self.lock:
                mime, body = self.dispatch(env)
            status = "200 OK"
        except (PermissionDenied, OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
            status, mime, body = "403 Forbidden", "application/json", b"{}"
        start_response(status, [("Content-Type", mime), ("Content-Length", str(len(body))),
                                ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                                ("X-Content-Type-Options", "nosniff")])
        return [body]

    def take_candidate(self):
        with self.lock:
            return self.registration.take_candidate()
