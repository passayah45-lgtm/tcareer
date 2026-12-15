"""Offline production-ledger handoff. Never connect, apply, fake or rewrite a migration."""
import csv
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import sys
from unittest.mock import patch

import django
import environ

from upgrade_inventory import ROOT, CLUSTER, git, MAIN, migrations


def extract(source):
    text = source.read_text(encoding="utf-8-sig")
    start = "===== APPLIED MIGRATION LEDGER =====\n"
    end = "\n===== EXISTING BACKUPS ====="
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError("Ambiguous ledger")
    status, raw = text.split(start)
    entries = csv.reader(raw.split(end)[0].splitlines())
    if next(entries) != ["app", "name", "applied"]:
        raise ValueError("Unexpected ledger format")
    applied = {}
    for app, name, when in entries:
        key = (app, name)
        if (not re.fullmatch(r"\w+", app) or not re.fullmatch(r"\d{4}_\w+", name)
                or key in applied or datetime.fromisoformat(when).tzinfo is None):
            raise ValueError("Invalid or duplicate record")
        applied[key] = when
    checked = re.findall(r"^\[X\]\s+(\w+)\.(\w+)$", status, re.M)
    if not checked or len(checked) != len(set(checked)) or "[ ]" in status:
        raise ValueError("Incomplete or duplicate production status")
    return applied, set(checked)


def reconcile(source, out, prior):
    from django.db.migrations.executor import MigrationExecutor

    applied, checked = extract(source)
    executor = MigrationExecutor(None)
    loader = executor.loader
    graph = loader.graph
    keys = set(graph.nodes)
    matched = keys.intersection(applied)
    legacy = applied.keys() - keys
    if loader.detect_conflicts() or loader.replacements:
        raise ValueError("Graph replacements or conflicts require manual review")
    if matched != checked:
        raise ValueError("Production status disagrees with ledger/graph")
    # Only these exact historical pairs are evidenced by the supplied installation.
    historical = {(label, name) for label, limit in (("default", 4), ("social_auth", 5))
                  for app, name in matched if app == "social_django" and int(name[:4]) <= limit}
    if legacy != historical or len(legacy) != 9:
        raise ValueError("Unexpected off-graph entries; preserve and investigate")
    product = {k for k, m in graph.nodes.items() if m.__module__.startswith("apps.")}
    if product & matched != set(prior):
        raise ValueError("Applied application history differs from comparison base")
    for key in matched:
        if any(p.key not in matched for p in graph.node_map[key].parents):
            raise ValueError("Applied child lacks applied parent")
    loader.applied_migrations = dict(applied)
    seen = set(matched)
    plan = []
    for migration, reverse in executor.migration_plan(graph.leaf_nodes()):
        key = migration.app_label, migration.name
        parents = sorted(parent.key for parent in graph.node_map[key].parents)
        if reverse or key in seen or not seen.issuperset(parents):
            raise ValueError("Not an ordered forward plan")
        ops = [type(op).__name__ for op in migration.operations]
        plan.append([len(plan) + 1, *key, "application" if key in product else "dependency",
                     ";".join(".".join(p) for p in parents), migration.atomic, ";".join(ops)])
        seen.add(key)
    if seen != keys:
        raise ValueError("Incomplete plan")
    for file, header, rows in (
        ("ordered-backlog.csv", ["step", "app", "name", "kind", "direct_parents", "atomic", "operations"], plan),
        ("ledger-comparison.csv", ["app", "name", "status"],
         [(*k, "legacy-retain" if k in legacy else "recorded" if k in matched else "pending")
          for k in sorted(keys | legacy)]),
    ):
        with (out / file).open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)
    print("Evidence sha256", hashlib.sha256(source.read_bytes()).hexdigest())
    print("Applied", len(applied), "checked", len(checked), "legacy", len(legacy),
          "application matches", len(matched & product), "graph", len(keys), "pending", len(plan))


if __name__ == "__main__":
    target = Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve()
    if target.parent != CLUSTER.parent / "evidence":
        raise ValueError("Use project storage wrapper")
    sys.path.insert(0, str(ROOT / "backend"))
    prior = migrations(git("ls-tree", "-r", "--name-only", MAIN, "--", "backend/apps"))
    with patch.object(environ.Env, "read_env"), patch.dict(os.environ, {
        "DJANGO_SETTINGS_MODULE": "config.settings.test", "SECRET_KEY": "offline",
        "DATABASE_URL": "postgresql://offline@127.0.0.1:1/unavailable",
        "GOOGLE_OAUTH_CLIENT_ID": "disabled", "GOOGLE_OAUTH_CLIENT_SECRET": "disabled",
    }, clear=True):
        django.setup()
        reconcile(Path(sys.argv[1]), target, prior)
