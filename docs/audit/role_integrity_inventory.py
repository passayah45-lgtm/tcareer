"""Generate documentation, without opening an application database or contacting services.

Run from the repository root under the development-storage wrapper with python -B.
Output is Markdown (not an access policy). No settings or permissions are mutated.
"""
import ast
import inspect
import json
import os
import sys
import textwrap
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACK = ROOT / "backend"
sys.path.insert(0, str(BACK))
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings.test",
                  DATABASE_URL="postgresql://unused@127.0.0.1:1/unavailable",
                  SECRET_KEY="offline-route-inventory-only", ALLOWED_HOSTS="localhost",
                  GOOGLE_OAUTH_CLIENT_ID="disabled", GOOGLE_OAUTH_CLIENT_SECRET="disabled")
import django
django.setup()
from django.urls import get_resolver, URLResolver
from django.db.backends.signals import connection_created


def forbid_connection(**kwargs):
    raise RuntimeError("Inventory must not use a database")


connection_created.connect(forbid_connection)
refs = defaultdict(set)
for f in sorted(BACK.rglob("test_*.py")):
    for fn in ast.walk(ast.parse(f.read_text(encoding="utf-8-sig"))):
        if isinstance(fn, ast.FunctionDef) and fn.name.startswith("test"):
            for call in ast.walk(fn):
                if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                        and call.func.id == "reverse" and call.args
                        and isinstance(call.args[0], ast.Constant)):
                    refs[call.args[0].value].add(f"{f.relative_to(BACK).as_posix()}::{fn.name}")


def locate(obj):
    try:
        obj = inspect.unwrap(obj)
        path = Path(inspect.getfile(obj)).resolve()
        if path.is_relative_to(ROOT):
            return f"{path.relative_to(ROOT).as_posix()}:{inspect.getsourcelines(obj)[1]}"
        return f"{obj.__module__}.{getattr(obj, '__qualname__', obj.__class__.__name__)}"
    except (TypeError, OSError):
        return "framework-generated"


rows = {}
leads = {}
duplicates = 0
def visit(patterns, prefix="", ns=""):
    global duplicates
    for p in patterns:
        path = prefix + str(p.pattern)
        if isinstance(p, URLResolver):
            visit(p.url_patterns, path, ns + (p.namespace + ":" if p.namespace else ""))
            continue
        cb = p.callback
        cls = getattr(cb, "cls", getattr(cb, "view_class", None))
        init = getattr(cb, "initkwargs", getattr(cb, "view_initkwargs", {}))
        gates = init.get("permission_classes", getattr(cls, "permission_classes", ()))
        gate = ", ".join(getattr(g, "__name__", type(g).__name__) for g in gates)
        framework = path.startswith("admin/")
        gate = gate or ("Django admin (endpoint/model-specific)" if framework else "native/custom; inspect")
        actions = getattr(cb, "actions", None)
        if actions is not None:
            handlers = [(m, getattr(cls, action)) for m, action in actions.items()]
        elif cls is not None:
            handlers = [(m, getattr(cls, m)) for m in init.get("http_method_names", cls.http_method_names)
                        if hasattr(cls, m) and m not in ("head", "options")]
        else:
            handlers = []
        for method, handler in handlers or [("dispatch", cb)]:
            if method in ("head", "options"):
                continue
            # DRF function views close over the original decorated implementation.
            if inspect.isfunction(handler):
                original = inspect.getclosurevars(handler).nonlocals.get("func")
                if inspect.isfunction(original):
                    handler = original
            name = ns + p.name if p.name else ""
            key = (path, method.upper())
            if key in rows:
                duplicates += 1
                continue
            kind = ("admin" if framework else "mixed/public" if "AllowAny" in gate
                    else "DRF gated" if gates else "native/custom")
            rows[key] = (kind, gate, locate(handler), name)
            if not framework:
                try:
                    node = ast.parse(textwrap.dedent(inspect.getsource(handler)))
                except (OSError, TypeError, SyntaxError):
                    continue
                names = {ast.unparse(c.func) for c in ast.walk(node) if isinstance(c, ast.Call)
                         and isinstance(c.func, (ast.Name, ast.Attribute))
                         and all(isinstance(v, (ast.Name, ast.Attribute, ast.Load)) for v in ast.walk(c.func))}
                leads[key] = sorted(n for n in names if n.startswith(("PermissionService.", "EntitlementService.",
                    "CandidateVisibilityService.", "PrivacyService.", "self.", "g.")) or
                    n.split(".")[-1].startswith(("can_", "may_", "require_", "ensure_", "authorize", "scoped",
                    "is_owner", "is_admin", "is_reviewer", "is_editor", "check_", "_require", "_authorized"))
                    or ("Service." in n and not n.startswith(("AuditService", "AnalyticsService"))))


visit(get_resolver().url_patterns)
if {"--write-permissions", "--check-permissions"}.intersection(sys.argv):
    from permission_inventory import inventory
    inventory(ROOT, rows, leads, locate, write="--write-permissions" in sys.argv)
    sys.exit(0)
if "--check-api" in sys.argv:
    # Keep the original evidence immutable. These are the three subsequently
    # reviewed changes, not an alternative source of runtime permissions.
    baseline = ROOT / "docs" / "platform-role-integrity-surface.md"
    expected = {}
    for line in baseline.read_text(encoding="utf-8").splitlines():
        if line.startswith("| `/api/"):
            route, verb, guard, *_ = line.split(" | ")
            expected[route[4:-1].replace("\\|", "|"), verb] = guard
    question = "api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/"
    expected[question + "approve/", "POST"] = "IsAuthenticated"
    expected[question + "structured-review/", "GET"] = "IsAuthenticated"
    expected["api/v1/courses/reviewer/lessons/<uuid:lesson_id>/preview/", "GET"] = "IsAuthenticated"
    expected["api/v1/platform/management/registration-alerts/", "PUT"] = "IsAuthenticated"
    base = "api/v1/learning/"
    scoped = base + "<slug:code>/"
    for route in (base + "languages/", scoped + "options/", scoped + "teachers/", scoped + "teachers/<uuid:pk>/",
                  scoped + "teachers/<uuid:pk>/reviews/"):
        expected[route, "GET"] = "AllowAny"
    for route, verbs in {
        base + "manage/": "GET POST", scoped + "plan/": "GET PUT",
        scoped + "study/academic/desk/": "GET POST",
        scoped + "study/academic/desk/<uuid:pk>/": "GET POST",
        scoped + "study/academic/desk/<uuid:pk>/editions/<int:number>/": "GET",
        scoped + "study/academic/options/": "GET", scoped + "study/academic/library/": "GET",
        scoped + "study/academic/library/<uuid:pk>/": "GET",
        scoped + "study/academic/library/<uuid:pk>/file/": "GET",
        scoped + "study/attempts/": "GET", scoped + "study/attempts/<uuid:pk>/": "GET PUT",
        scoped + "study/practice/<uuid:resource>/start/": "GET POST",
        scoped + "teaching-offer/": "GET PUT", scoped + "teaching-offer/publish/": "POST",
        scoped + "reviews/offers/": "GET", scoped + "reviews/offers/<uuid:pk>/": "POST",
    }.items():
        for verb in verbs.split():
            expected[route, verb] = "IsAuthenticated"
    for suffix, verbs in {"": "GET", "desk/": "GET POST", "decision/": "POST", "start/": "POST",
                          "submit/": "POST", "outcome/": "POST", "pdf/": "GET"}.items():
        route = "api/v1/certificates/language/" + suffix
        if suffix not in ("", "desk/"):
            route += "<uuid:pk>/"
        for verb in verbs.split():
            expected[route, verb] = "IsAuthenticated"
    for route, verbs in {"learner": "GET PATCH", "photo": "GET PUT DELETE", "email-change": "POST"}.items():
        for verb in verbs.split():
            expected[f"api/v1/auth/me/{route}/", verb] = "IsAuthenticated, IsStudent"
    expected["api/v1/auth/me/security-enrollment/", "POST"] = "IsAuthenticated, HeldOwner"
    for verb in ("GET", "POST"):
        expected["api/v1/english/self-practice/", verb] = "IsAuthenticated"
    current = {key: row[1] for key, row in rows.items() if key[0].startswith("api/")}
    changes = [(*key, expected.get(key), current.get(key))
               for key in sorted(expected.keys() | current.keys()) if expected.get(key) != current.get(key)]
    gated = sum(row[0] == "DRF gated" for row in rows.values())
    if changes or gated != 470 + 23 + 8 + 6 + 1 + 2 + 1 or duplicates != 2:
        raise SystemExit(f"Review API drift: gated={gated}, duplicates={duplicates}, changes={changes}")
    print(f"Matched {len(current)} API method/guard pairs; {gated} gated methods.")
    sys.exit(0)

observed = defaultdict(lambda: defaultdict(set))
evidence_only = "--evidence-only" in sys.argv
for evidence in (v for v in sys.argv[1:] if v != "--evidence-only"):
    for test, requests in json.loads(Path(evidence).read_text()).items():
        for path, method, status in requests:
            # Django strips a nested regex's leading anchor when joining ResolverMatch.route.
            if (path, method) not in rows:
                aliases = [r for r, m in rows if m == method and r.replace("/^", "/") == path]
                if len(aliases) == 1:
                    path = aliases[0]
            observed[(path, method)][status].add(test)
out = ROOT / "docs" / "platform-role-integrity-surface.md"
if evidence_only:
    dest = Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve()
    if not dest.is_relative_to(Path("D:/T-Career-Development/evidence").resolve()):
        raise RuntimeError("Use the project-specific evidence directory")
    out = dest / out.name
with out.open("w", encoding="utf-8", newline="\n") as f:
    def line(s=""):
        print(s, file=f)
    line("# Authorization surface index")
    line()
    line("Offline Django test-settings resolver. One row per route and declared business HTTP method; native dispatch is a single unresolved entry, not an inferred verb. HEAD/OPTIONS omitted; repeated identical registrations counted once, first resolver match retained. Framework-generated variations can still alias the same business operation. Mixed/public entries may protect individual fields or actions. Source is the first handler, not necessarily the ultimate service. Every row defaults to **not individually verified** unless the reconciliation explicitly credits a test assertion. Named-test references are discovery evidence, not verified decisions or coverage; literal and helper-built URLs may have tests not matched here.")
    line()
    for kind in ("DRF gated", "admin", "mixed/public", "native/custom"):
        selected = [k for k, v in rows.items() if v[0] == kind]
        line(f"- {kind}: {len(set(k[0] for k in selected))} route templates; {len(selected)} entries.")
    line(f"- Total: {len(set(k[0] for k in rows))} unique route templates; {len(rows)} entries; {duplicates} duplicate method registrations.")
    line()
    for label, predicate in [("success", lambda s: 200 <= s < 300),
                             ("denial-shaped", lambda s: s in (401, 403, 404))]:
        line(f"- Fresh {label} test-client responses on DRF-gated entries: "
             f"{sum(any(predicate(s) for s in observed[k]) for k,v in rows.items() if v[0]=='DRF gated')}. "
             "Response shape is not proof of an authorization assertion; 404 may simply mean absent.")
    line()
    if evidence_only:
        line("## Gated method observation gaps")
        line("No matching response is a coverage gap, not permission. Two response shapes are not a matched-pair test.")
        line()
        line("| Prefix | Declared | Observed | Both 2xx and denial-shaped | No observation |")
        line("|---|---:|---:|---:|---:|")
        groups = defaultdict(list)
        for key, row in rows.items():
            if row[0] == "DRF gated":
                groups[key[0].removeprefix("api/v1/").split("/")[0]].append(key)
        for group, keys in [*sorted(groups.items()), ("Total", sum(groups.values(), []))]:
            count = sum(bool(observed[key]) for key in keys)
            both = sum(any(200 <= s < 300 for s in observed[key]) and
                       any(s in (401, 403, 404) for s in observed[key]) for key in keys)
            line(f"| {group} | {len(keys)} | {count} | {both} | {len(keys)-count} |")
        line()
        line("## Operation index")
        line()
    line("| Route | Method | Entry guard | Implementation | Named-test reference IDs | Observed statuses (instrumented test clients only) |")
    line("|---|---|---|---|---|---|")
    linked = sorted(set().union(*(refs[v[3]] for v in rows.values())))
    numbers = {v: str(i) for i, v in enumerate(linked, 1)}
    for (p, m), (_, guard, src, name) in sorted(rows.items()):
        p = p.replace("|", "\\|")
        template = p.replace("\\|", "|")
        statuses = (sorted({s for (r, _), results in observed.items() if r == template for s in results})
                    if m == "DISPATCH" else sorted(observed.get((template, m), {})))
        line(f"| `/{p}` | {m} | {guard} | {src} | {', '.join(numbers[t] for t in sorted(refs[name])) or '-'} | {', '.join(map(str,statuses)) or '-'} |")
    line()
    line("## Named test references (relative to backend)")
    for target, n in numbers.items():
        line(f"- {n}: `{target}`")
    line()
    line("## Business operation trace leads")
    line("Calls below are syntactic leads from each handler, including alternative branches. A call is not proof that it enforces the right principal. Follow the linked implementation for nested services, queryset ownership, class permissions, serializers and conditional actions. A dash means unresolved, not unrestricted. For current decision and test credit see the role matrix and verification ledger.")
    line("| Operation | Direct service / guard references |")
    line("|---|---|")
    for key, row in sorted(rows.items()):
        if row[0] != "admin":
            route = key[0].replace("|", "\\|")
            line(f"| {key[1]} `/{route}` | {', '.join(leads.get(key, [])) or '-'} |")
    from django.contrib import admin
    line()
    line("## Registered model administration")
    line("Inherited framework permission methods are model permissions, not evidence of a domain-specific check. Per-instance, bulk and delegated actions require separate acceptance.")
    line("| Model | Admin class | Locally overridden authorization / persistence hooks |")
    line("|---|---|---|")
    for model, cfg in sorted(admin.site._registry.items(), key=lambda i:i[0]._meta.label):
        hooks = [n for n in type(cfg).__dict__ if n.startswith("has_") or n in
                 ("save_model","delete_model","delete_queryset","get_queryset","get_readonly_fields","get_actions","actions")]
        line(f"| {model._meta.label} | {locate(type(cfg))} | {', '.join(sorted(hooks)) or 'No local override on class; inspect inherited behavior'} |")
    line()
    line("## Frontend and non-HTTP surfaces")
    line("Pages are navigation entry points, not authorization guards. The following companion index identifies implementations for manual review, not successful live tests.")
    for base, pattern in [("frontend/src/app", "page.tsx"), ("frontend/src/app", "route.ts"),
                          ("backend", "admin.py"), ("backend", "*task*.py"), ("backend", "*consumer*.py"),
                          ("backend", "*routing*.py"), ("backend", "*serializer*.py"),
                          ("backend", "*websocket*.py"), ("backend/tasks", "*.py"),
                          ("frontend/classroom", "*.mjs"), ("tools/classroom", "*.mjs"),
                          ("backend/apps", "*service*.py"), ("backend/services", "*.py")]:
        paths = sorted(p for p in (ROOT / base).rglob(pattern)
                       if not any(part in ("node_modules", "__pycache__", "tests", "migrations") for part in p.parts))
        line(f"### {base}: {pattern} ({len(paths)})")
        for p in paths:
            line(f"- `{p.relative_to(ROOT).as_posix()}`")
print(f"{len(rows)} dispatch entries; {len(set(k[0] for k in rows))} route templates; "
      + str(dict(Counter(v[0] for v in rows.values()))))
