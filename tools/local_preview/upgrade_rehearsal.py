"""Forward-only upgrade rehearsal on new synthetic databases in the pinned D: cluster."""
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter
import uuid

import psycopg2
from psycopg2 import sql
import portable_role_gate as qa

BASE = "22d951f75383701f9b7edb49552112c9ff0500c8"
MAIN = "8a5498d33cb99e09ab489b284303081c18cb0903"


def markers(apps):
    def create(label, **kw):
        model = apps.get_model(label)
        for field in model._meta.concrete_fields:
            if field.name in kw or field.null or field.has_default():
                continue
            if field.is_relation and field.related_model._meta.label in ids:
                kw[field.attname] = ids[field.related_model._meta.label]
        obj = model.objects.create(**kw)
        ids[label] = obj.pk
        return obj
    ids = {}
    u = create("users.User", email="upgrade@example.invalid", password="!", role="student")
    course = create("courses.Course", title="Upgrade fixture", slug="fixture")
    enrollment = create("courses.Enrollment", status="completed")
    create("certificates.Certificate", cert_number="TC-TEST-RESTORE", enrollment=enrollment,
           user=u, course=course)
    create("organizations.Organization", name="Fixture", slug="fixture", organization_type="company")
    create("jobs.JobListing", title="History")
    create("jobs.JobApplication", candidate=u)
    create("social_django.UserSocialAuth", user=u, provider="google-oauth2",
           uid="upgrade@example.invalid")
    return ids


def digest(options, name):
    with psycopg2.connect(**options, dbname=name) as conn, conn.cursor() as c:
        c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")
        result = {}
        for table, in c.fetchall():
            c.execute(sql.SQL("SELECT to_jsonb(t)::text FROM {} t ORDER BY 1").format(sql.Identifier(table)))
            result[table] = hashlib.sha256(json.dumps(c.fetchall()).encode()).hexdigest()
        return result


def export_ledger(options, name, path):
    with psycopg2.connect(**options, dbname=name) as conn, conn.cursor() as c:
        c.execute("SELECT app,name FROM django_migrations ORDER BY app,name")
        with path.open("x", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["app","name"])
            writer.writerows(c.fetchall())


def main():
    out = Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve()
    if out.parent != qa.BASE.parent / "evidence" or (out / "before.dump").exists():
        raise RuntimeError("Fresh D: evidence directory required")
    qa.check()
    token = uuid.uuid4().hex[:12]
    old, restored = "upgrade_" + token, "restore_" + token
    options = dict(host=qa.HOST, port=qa.PORT, user=qa.USER, password=qa.PASS.read_text().strip())
    admin = psycopg2.connect(**options, dbname="postgres")
    admin.autocommit = True
    with admin.cursor() as c:
        for name in (old, restored):
            c.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    admin.close()
    print(out, old, restored, flush=True)
    qa.configure("common")
    os.environ["DATABASE_URL"] = os.environ["DATABASE_URL"].rsplit("/", 1)[0] + "/" + old
    import django
    django.setup()
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from django.core.management import call_command

    def forward(name, revision=None):
        if connection.settings_dict["NAME"] != name or name not in (old, restored):
            raise RuntimeError("Wrong rehearsal target")
        executor = MigrationExecutor(connection)
        graph = executor.loader.graph
        nodes = set(graph.nodes)
        if revision:
            paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", revision,
                                              "--", "backend/apps"], cwd=qa.ROOT, text=True)
            expected = {(Path(p).parts[2], Path(p).stem) for p in paths.splitlines()
                        if "/migrations/" in p and Path(p).stem[0].isdigit() and p.endswith(".py")}
            if expected - nodes:
                raise RuntimeError(expected - nodes)
            # Model a normal framework install, not only dependencies of the product.
            # The pre-upgrade social-auth package ended at 0017.
            first_party = {key[0] for key, migration in graph.nodes.items()
                           if migration.__module__.startswith("apps.")}
            nodes = expected | {key for key in nodes if key[0] not in first_party
                                and (key[0] != "social_django" or key[1][:4] <= "0017")}
        targets = sorted(n for n in nodes if not any(ch.key in nodes for ch in graph.node_map[n].children))
        plan = executor.migration_plan(targets)
        if any(reverse for _, reverse in plan):
            raise RuntimeError("Unexpected reverse operation")
        start = perf_counter()
        state = executor.migrate(targets, plan=plan)
        print(revision or "candidate", len(plan), "forward", round(perf_counter()-start, 3), flush=True)
        return state.apps

    apps = forward(old, BASE)
    export_ledger(options, old, out / "reported.csv")
    keys = markers(apps)
    def values(apps):
        return {label: apps.get_model(label).objects.values().get(pk=key) for label, key in keys.items()}
    original = values(apps)
    connection.close()
    flags = ["-h", qa.HOST, "-U", qa.USER, "-p", str(qa.PORT), "--no-owner", "--no-acl"]
    archive = out / "before.dump"
    for program, args in [("pg_dump", ["-Fc", "-f", archive, old]),
                          ("pg_restore", ["--exit-on-error", "--single-transaction", "-d", restored, archive])]:
        start = perf_counter()
        subprocess.run([qa.BIN / (program+".exe"), *flags, *args], check=True,
                       env={**os.environ, "PGPASSWORD": options["password"]})
        print(program, round(perf_counter()-start, 3), flush=True)
    before = digest(options, old)
    if before != digest(options, restored):
        raise RuntimeError("Restore mismatch")
    print(len(before), "table digests match", archive.stat().st_size, "bytes", flush=True)
    connection.settings_dict["NAME"] = restored
    forward(restored, MAIN)
    export_ledger(options, restored, out / "main.csv")
    current = forward(restored)
    if current.get_model("social_django.UserSocialAuth").objects.get(
            pk=keys["social_django.UserSocialAuth"]).id_key != "email":
        raise RuntimeError("Historical sign-in identifier mapping requires review")
    call_command("migrate", interactive=False, verbosity=0)
    export_ledger(options, restored, out / "final.csv")
    after = values(current)
    for label, record in original.items():
        changed = [key for key, value in record.items() if key not in after[label] or after[label][key] != value]
        if changed:
            raise RuntimeError((label, changed))
    engine = MigrationExecutor(connection)
    engine.loader.check_consistent_history(connection)
    if engine.migration_plan(engine.loader.graph.leaf_nodes()) or before != digest(options, old):
        raise RuntimeError("Remaining migrations or original changed")
    print("Markers and original preserved:", sorted(keys), flush=True)


if __name__ == "__main__":
    main()
