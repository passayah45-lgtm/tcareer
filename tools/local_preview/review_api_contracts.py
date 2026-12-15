"""Cross-reference raw spectacular diagnostics with effective method metadata, offline."""
import csv
import inspect
import os
import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import django
import environ

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


def review(out, diagnostics):
    from drf_spectacular.generators import SchemaGenerator
    from rest_framework.permissions import AllowAny
    from apps.users.session_security import SessionAuthentication

    source = {}
    with diagnostics.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["id"] != "drf_spectacular.W002":
                continue
            path, handler = re.search(r"^(.+?\.py):(?:\d+:)? Error \[([^\]]+)\]",row["message"]).groups()
            key = Path(path).relative_to(ROOT).as_posix(), handler.split(" > ")[0]
            if key in source:
                raise RuntimeError("Ambiguous warning: "+str(key))
            source[key] = []
    generator = SchemaGenerator()
    doc = generator.get_schema(public=True)
    findings = []
    for path, _, method, view in generator._get_paths_and_endpoints():
        cls = type(view)
        callback = getattr(view, method.lower())
        func = inspect.getclosurevars(callback).nonlocals.get("func", callback)
        file = Path(inspect.getsourcefile(func)).resolve()
        key = (file.relative_to(ROOT).as_posix(), cls.__name__) if file.is_relative_to(ROOT) else None
        if key not in source and cls.__module__.startswith(("apps.", "common.")):
            key = ("backend/" + cls.__module__.replace(".", "/") + ".py", cls.__name__)
        if key not in source:
            continue
        op = doc["paths"].get(path, {}).get(method.lower(), {})
        security = op.get("security", [])
        public = not view.permission_classes or AllowAny in view.permission_classes
        bearer = SessionAuthentication in view.authentication_classes
        requires_token = not public and bearer
        auth_mismatch = requires_token and (not any("jwtAuth" in s for s in security) or {} in security)
        code = inspect.getsource(func)
        body = op.get("requestBody", {}).get("content", {})
        media = {mime for r in op.get("responses", {}).values() for mime in r.get("content", {})}
        read = method in ("GET","HEAD")
        opaque = not media or "unspecified request body" in str(body)
        binary = re.search(r"FileResponse|HttpResponse\(|StreamingHttpResponse|redirect\(",code)
        if not op or auth_mismatch:
            group = "inspect-security-or-omission"
        elif path.startswith(("/api/v1/payments/", "/api/v1/ai/")):
            group = "held-provider"
        elif binary:
            group = "nonstandard-media-or-status"
        elif not read and public:
            group = "public-mutation"
        elif not read:
            group = "authenticated-mutation"
        elif public:
            group = "public-read"
        else:
            group = "protected-read"
        source[key].append(group)
        findings.append([*key,method,path,group,";".join(p.__name__ for p in view.permission_classes),
                         requires_token,auth_mismatch,op.get("operationId","absent"),";".join(sorted(media)),
                         ";".join(sorted(body)),opaque])
    with (out/"contract-review.csv").open("x",newline="",encoding="utf-8") as stream:
        writer=csv.writer(stream)
        writer.writerow(["module","handler","method","path","triage","permission","expects_bearer",
                         "security_discrepancy","operation","response_types","request_types","opaque"])
        writer.writerows(findings)
    unpaired = [key for key, rows in source.items() if not rows]
    print("handlers",len(source),"unpaired",len(unpaired),"operations",len(findings),
          Counter(r[4] for r in findings),"opaque",sum(r[-1] for r in findings))
    if unpaired:
        print("Inspect",unpaired[:4])
    if unpaired or any(r[4]=="inspect-security-or-omission" for r in findings):
        raise SystemExit("Unresolved mapping or security metadata; inspect report")


if __name__ == "__main__":
    directory = Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve()
    if directory.parent != Path("D:/T-Career-Development/evidence"):
        raise SystemExit("Use D: wrapper")
    with patch.object(environ.Env, "read_env"), patch.dict(os.environ, {
            "DJANGO_SETTINGS_MODULE":"config.settings.test","SECRET_KEY":"offline-review-only",
            "GOOGLE_OAUTH_CLIENT_ID":"disabled","GOOGLE_OAUTH_CLIENT_SECRET":"disabled",
            "DATABASE_URL":"postgresql://offline@127.0.0.1:1/unused"},clear=True):
        django.setup()
        review(directory,Path(sys.argv[1]))
