"""Read-only candidate browser exercise on an isolated rehearsal database."""
import os
import re
import subprocess
import sys
from threading import Thread
from wsgiref.simple_server import make_server

import portable_role_gate as qa

name = sys.argv[1]
if not re.fullmatch("restore_[a-f0-9]{12}", name):
    raise ValueError("Rehearsal only")
qa.check()
qa.configure("common")
os.environ["DATABASE_URL"] = os.environ["DATABASE_URL"].rsplit("/", 1)[0]+"/"+name
from django.core.wsgi import get_wsgi_application

app = get_wsgi_application()
from django.db import connection

if connection.settings_dict["NAME"] != name:
    raise RuntimeError("Unexpected DB")
connection.settings_dict.setdefault("OPTIONS", {})["options"] = "-c default_transaction_read_only=on"
connection.close()
with connection.cursor() as cur:
    cur.execute("SHOW transaction_read_only")
    if cur.fetchone() != ("on",):
        raise RuntimeError("Not read-only")
with make_server("127.0.0.1", 0, app) as http:
    thread = Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        child = subprocess.run(["node", "tests/upgrade-smoke.mjs"], cwd=qa.ROOT/"frontend",
            env={**os.environ, "TCAREER_RESTORED_PORT":str(http.server_port)}, timeout=180)
        sys.exit(child.returncode)
    finally:
        http.shutdown()
        thread.join()
