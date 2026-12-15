"""Rehearse supplied identifiers using ONLY the prior synthetic baseline, never owner records."""
import csv
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from uuid import uuid4

import psycopg2
from psycopg2 import sql

import portable_role_gate as qa
from ledger_evidence import extract


def main():
    source, plan = map(Path, sys.argv[1:])
    out = Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve()
    base = qa.BASE.parent / "evidence"
    dump = base / "0310ef1c408749a8a2967b90b4550679/before.dump"
    if out.parent != base or hashlib.sha256(dump.read_bytes()).hexdigest() != (
        "a91c379ea264b8f0a6dbc04ca4490bf91eec4706e659e154121344b8d81ca896"
    ):
        raise ValueError("Expected isolated synthetic backup")
    applied, checked = extract(source)
    legacy = applied.keys() - checked
    if len(checked) != 138 or len(legacy) != 9 or {app for app, _ in legacy} != {"default","social_auth"}:
        raise ValueError("Unexpected fixture")
    with plan.open(encoding="utf8") as f:
        expected = [(r["app"], r["name"]) for r in csv.DictReader(f)]
    qa.check()
    target = "tc_rehearsal_" + uuid4().hex[:12]
    options = dict(host=qa.HOST, port=qa.PORT, user=qa.USER, password=qa.PASS.read_text().strip())
    admin = psycopg2.connect(**options, dbname="postgres")
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(target)))
    admin.close()
    print("Synthetic only", target, flush=True)
    subprocess.run([qa.BIN / "pg_restore.exe", "-h", qa.HOST, "-p", str(qa.PORT), "-U", qa.USER,
                    "--exit-on-error", "--no-acl", "--no-owner", "--single-transaction", "-d", target, dump],
                   check=True, env={**os.environ, "PGPASSWORD": options["password"]})
    qa.configure("common")
    os.environ["DATABASE_URL"] = os.environ["DATABASE_URL"].rsplit("/", 1)[0]+"/"+target
    import django
    django.setup()
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from django.db.migrations.recorder import MigrationRecorder

    with connection.cursor() as cur:
        cur.execute("SELECT current_database()")
        if cur.fetchone() != (target,) or connection.settings_dict["HOST"] != "127.0.0.1":
            raise RuntimeError("Wrong target")
    executor = MigrationExecutor(connection)
    graph = executor.loader.graph
    recorded = set(executor.loader.applied_migrations)
    if not recorded <= checked or legacy.intersection(graph.nodes):
        raise RuntimeError("Unexpected prior graph")
    targets = sorted(k for k in checked if not any(c.key in checked for c in graph.node_map[k].children))
    initial = executor.migration_plan(targets)
    if any(reverse for _, reverse in initial):
        raise RuntimeError("Not a forward rehearsal")
    executor.migrate(targets, plan=initial)
    recorder = MigrationRecorder(connection)
    if set(recorder.applied_migrations()) != checked:
        raise RuntimeError("Incorrect historical baseline")
    # Fixture only: no active graph step is recorded without executing it.
    for app, name in sorted(legacy):
        recorder.migration_qs.create(app=app, name=name, applied=datetime(2026, 1, 1, tzinfo=timezone.utc))
    before = {k: row.applied for k, row in recorder.applied_migrations().items()}
    if before.keys() != applied.keys():
        raise RuntimeError("Fixture mismatch")
    executor = MigrationExecutor(connection)
    executor.loader.check_consistent_history(connection)
    steps = executor.migration_plan(graph.leaf_nodes())
    if any(reverse for _, reverse in steps) or [(m.app_label, m.name) for m,_ in steps] != expected:
        raise RuntimeError("Backlog discrepancy")
    print("Forward plan matched", len(steps), "prior", len(before), flush=True)
    start = perf_counter()
    executor.migrate(graph.leaf_nodes(), plan=steps)
    elapsed = perf_counter()-start
    final = MigrationExecutor(connection)
    final.loader.check_consistent_history(connection)
    after = recorder.applied_migrations()
    if final.migration_plan(graph.leaf_nodes()) or set(after) != set(before).union(expected):
        raise RuntimeError("Unreconciled ledger")
    if any(after[k].applied != ts for k, ts in before.items()):
        raise RuntimeError("Changed original ledger row")
    with connection.cursor() as cur:
        cur.execute("SELECT count(*) FROM users WHERE email='upgrade@example.invalid'")
        if cur.fetchone() != (1,):
            raise RuntimeError("Lost synthetic marker")
    print("Final ledger",len(after),"preserved",len(before),"legacy",len(legacy),"pending 0",round(elapsed,3),"s")


if __name__ == "__main__":
    main()
