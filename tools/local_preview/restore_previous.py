"""Check rollback after an isolated upgrade; never touch a production or acceptance DB."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter
from uuid import uuid4

import psycopg2
from psycopg2 import sql

import portable_role_gate as qa
from upgrade_rehearsal import digest


def main():
    name, run = sys.argv[1:]
    if not re.fullmatch("upgrade_[a-f0-9]{12}", name) or not re.fullmatch("[a-f0-9]{32}", run):
        raise ValueError("Expected a rehearsal identity and its evidence run")
    source = qa.BASE.parent / "evidence" / run / "before.dump"
    if source.resolve() != source or not source.is_file():
        raise ValueError("Expected a private synthetic rehearsal backup")
    qa.check()
    options = dict(host=qa.HOST, port=qa.PORT, user=qa.USER, password=qa.PASS.read_text().strip())
    expected = digest(options, name)
    target = "rollback_" + uuid4().hex[:12]
    admin = psycopg2.connect(**options, dbname="postgres")
    admin.autocommit = True
    with admin.cursor() as c:
        c.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(target)))
    admin.close()
    start = perf_counter()
    subprocess.run([qa.BIN/"pg_restore.exe", "-h", qa.HOST, "-p", str(qa.PORT), "-U", qa.USER,
                    "--exit-on-error", "--no-acl", "--no-owner", "--single-transaction",
                    "-d", target, source], check=True, env={**os.environ,"PGPASSWORD":options["password"]})
    elapsed = perf_counter()-start
    if digest(options, target) != expected:
        raise RuntimeError("Rollback data mismatch")
    with psycopg2.connect(**options, dbname=target) as conn, conn.cursor() as c:
        c.execute("SELECT COUNT(*) FROM django_migrations")
        count = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM users WHERE email=%s", ("upgrade@example.invalid",))
        if c.fetchone()[0] != 1:
            raise RuntimeError("Missing marker")
    print("Local rollback:", target, len(expected), "matching tables,", count,
          "migration rows,", round(elapsed, 3), "s", hashlib.sha256(source.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
