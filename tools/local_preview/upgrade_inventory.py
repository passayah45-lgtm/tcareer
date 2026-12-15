"""Offline release diff. Optional CSV input contains only app,name. Never calls a service."""
import argparse
import ast
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from upgrade_rehearsal import BASE, MAIN
from portable_role_gate import BASE as CLUSTER, ROOT

MIG = re.compile(r"^backend/apps/(\w+)/migrations/(\d+_\w+)\.py$")
PRIVATE = re.compile(r"(^|/)(\.env($|\.)|.*\.(key|pfx|pem|sql|dump|sqlite3|log|p12)$|credentials|backups/)", re.I)
PATTERN = r"-----BEGIN ([A-Z0-9]+ )?PRIVATE KEY-----|AKIA[A-Z0-9]{16}|gh[pousr]_[a-zA-Z0-9]{30,}|sk_live_[a-zA-Z0-9]{16,}"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").splitlines()


def migrations(paths):
    return {match.groups(): p for p in paths if (match := MIG.fullmatch(p))}


def file_info(path):
    file = ROOT / path
    if not file.is_file():
        return ("absent", 0, False)
    if not file.resolve().is_relative_to(ROOT) or file.is_symlink() or PRIVATE.search(path):
        return ("withheld", 0, True)
    data = file.read_bytes()
    return hashlib.sha256(data).hexdigest(), len(data), bool(re.search(PATTERN.encode(), data))


def compare(keys, input_csv):
    if not input_csv:
        return set(), set(), set()
    with input_csv.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream)
        if next(rows, None) != ["app", "name"]:
            raise ValueError("Export only app,name from django_migrations")
        entries = []
        for row in rows:
            if len(row) != 2 or not all(re.fullmatch(r"\w+", part) for part in row):
                raise ValueError("Invalid ledger entry")
            entries.append(tuple(row))
    if not entries or len(set(entries)) != len(entries):
        raise ValueError("Empty or duplicate ledger entries")
    applied = set(entries)
    return keys - applied, applied - keys, applied & keys


def graph_review(out, ledger):
    """Read the Django graph without connecting to a database or reading a deployment .env."""
    import django
    import environ
    from unittest.mock import patch

    sys.path.insert(0, str(ROOT / "backend"))
    with patch.object(environ.Env, "read_env"), patch.dict(os.environ, {
        "DJANGO_SETTINGS_MODULE": "config.settings.test", "SECRET_KEY":"offline-inventory-only",
        "DATABASE_URL":"postgresql://unused@127.0.0.1:1/unavailable",
        "GOOGLE_OAUTH_CLIENT_ID":"offline", "GOOGLE_OAUTH_CLIENT_SECRET":"offline",
    }, clear=True):
        django.setup()
        from django.db.migrations.loader import MigrationLoader
        loader = MigrationLoader(None)
        graph = loader.graph
        nodes = set(graph.nodes)
        _, unexpected, done = compare(nodes, ledger)
        missing = [(key, parent.key) for key in sorted(done)
                   for parent in graph.node_map[key].parents if parent.key not in done]
        ordered = dict.fromkeys(k for leaf in graph.leaf_nodes() for k in graph.forwards_plan(leaf))
        with (out / "graph.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["app","name","ledger","parents"])
            for key in ordered:
                status = "unknown" if not ledger else "recorded" if key in done else "pending"
                writer.writerow([*key,status,";".join(sorted(".".join(p.key) for p in graph.node_map[key].parents))])
        return dict(nodes=len(nodes),missing_parents=missing,unrecognized=sorted(unexpected),
                    conflicts=loader.detect_conflicts())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path)
    args = parser.parse_args()
    out = Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve()
    if out.parent != CLUSTER.parent / "evidence":
        raise RuntimeError("Expected D: wrapper")
    def paths(ref):
        return set(git("ls-tree", "-r", "--name-only", ref))
    reported, main = paths(BASE), paths(MAIN)
    tracked = set(git("ls-files"))
    new = set(git("ls-files", "--others", "--exclude-standard"))
    ignored = git("ls-files", "--others", "--ignored", "--exclude-standard", "--directory")
    candidate = (tracked | new) - set(git("ls-files", "--deleted"))
    modified = set(git("diff", "--name-only", "--no-renames", MAIN))
    diff = modified | new
    reported_diff = set(git("diff", "--name-only", "--no-renames", BASE)) | new
    flagged = []
    with (out / "manifest.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["path","vs_main","vs_reported","git","bytes","sha256_or_exception","review"])
        for p in sorted(candidate | main | reported):
            def delta(ref, changes):
                return "removed" if p not in candidate else "added" if p not in ref else "changed" if p in changes else "="
            digest, size, review = file_info(p)
            if review:
                flagged.append(p)
            writer.writerow([p, delta(main, diff), delta(reported, reported_diff),
                             "untracked" if p in new else "tracked" if p in tracked else "absent",
                             size, digest, review])
    keys = migrations(candidate)
    old, upstream = migrations(reported), migrations(main)
    pending, unknown, present = compare(set(keys), args.ledger)
    with (out / "migration-review.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["app","name","reported_tree","main_tree","ledger","dependencies","operations","path"])
        for key,p in sorted(keys.items()):
            tree = ast.parse((ROOT / p).read_text(encoding="utf-8-sig"))
            deps = [ast.unparse(n.value) for n in ast.walk(tree) if isinstance(n,ast.Assign)
                    and any(isinstance(t,ast.Name) and t.id=="dependencies" for t in n.targets)]
            ops = sorted({n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call)
                          and isinstance(n.func,ast.Attribute) and ast.unparse(n.func.value)=="migrations"})
            writer.writerow([*key,key in old,key in upstream,
                             "pending" if key in pending else "recorded" if key in present else "unknown",
                             ";".join(deps),";".join(ops),p])
    report = dict(head=git("rev-parse","HEAD")[0], main=MAIN, reported=BASE, tracked=len(tracked),
                  untracked=len(new), delta_main=len(diff), delta_reported=len(reported_diff),
                  excluded=ignored, review=flagged,
                  pattern_history=git("log","--format=%H","-G"+PATTERN, MAIN+"..HEAD"),
                  migrations=[len(old),len(upstream),len(keys)],
                  app_graph_missing=sorted((old.keys() | upstream.keys()) - keys.keys()),
                  modified_older=sorted(set(upstream.values()) & modified),
                  extra_by_app={app:sum(k[0]==app and k not in upstream for k in keys)
                                for app in sorted({k[0] for k in keys if k not in upstream})},
                  migration_ledger=None if not args.ledger else
                  dict(pending=len(pending), recorded=len(present), review_external_or_unknown=sorted(unknown)),
                  hash=hashlib.sha256((out/"manifest.csv").read_bytes()).hexdigest())
    review = graph_review(out, args.ledger)
    report["dependencies"] = review
    with (out / "overview.json").open("x",encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(out, {k:len(v) if k in ("excluded","review","pattern_history") else v
                for k,v in report.items() if k!="migration_ledger"})
    if args.ledger:
        print("pending",len(pending),"recorded",len(present),"third-party or unknown",len(unknown))
    if (report["app_graph_missing"] or report["modified_older"] or review["missing_parents"]
            or review["unrecognized"] or review["conflicts"]):
        raise SystemExit("STOP: reconcile graph drift before approval.")


if __name__ == "__main__":
    main()
