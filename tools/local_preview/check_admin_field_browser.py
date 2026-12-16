"""Serve real admin form and its allowlisted static assets on a temporary loopback port."""
import os
import subprocess
import threading
from pathlib import Path
from wsgiref.simple_server import make_server

from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.wsgi import get_wsgi_application


class AdminAssets(StaticFilesHandler):
    def _should_handle(self, path):
        return (path.startswith("/static/admin/") or path in {
            "/static/tcareer/admin-field-labels.js", "/static/tcareer/admin-field-labels.css",
        }) and super()._should_handle(path)


def run():
    script = Path(__file__).resolve().parents[2] / "frontend/tests/required-field-conditions.mjs"
    with make_server("127.0.0.1", 0, AdminAssets(get_wsgi_application())) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            subprocess.run(["node", str(script)], check=True, env={
                **os.environ, "TCAREER_ADMIN_PREVIEW_PORT": str(server.server_port),
            })
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    run()
