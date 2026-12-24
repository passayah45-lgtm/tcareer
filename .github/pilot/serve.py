"""Short-lived, read-only preview. Never route requests to Django or the network."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path("out").resolve(strict=True)


class Preview(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        path = url.path
        if path == "/":
            path = "/index.html"
        if (path not in {"/index.html", "/brand/tcareer.png"} and
                not path.startswith("/_next/static/")):
            return self.send_error(404)
        file = (ROOT / path[1:]).resolve()
        if not file.is_relative_to(ROOT) or not file.is_file():
            return self.send_error(404)
        data = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", guess_type(file)[0] or "application/octet-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self' 'unsafe-inline'; "
                         "script-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
                         "connect-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


ThreadingHTTPServer(("127.0.0.1", 4301), Preview).serve_forever()
