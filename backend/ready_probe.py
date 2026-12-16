"""Loopback only. A redirect, liveness response or stale release is never readiness."""
import http.client
import json
import os
import re


def ready(response, expected):
    if response.status != 200 or response.headers.get_content_type() != "application/json":
        return False
    body = response.read(65537)
    if len(body) > 65536:
        return False
    data = json.loads(body)
    return (
        data["service"] == "tcareer-api"
        and data["status"] == "ok"
        and data["release"]["git_sha"] == expected
        and all(data["checks"][name]["status"] == "ok" for name in ("database", "cache", "storage"))
    )


def main():
    sha = os.environ.get("GIT_SHA", "")
    if not re.fullmatch("[0-9a-f]{40}", sha):
        return 1
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=7)
    try:
        # Match the internal proxy scheme without changing public redirect policy.
        conn.request("GET", "/api/v1/health/ready/", headers={
            "Host": "localhost:8000", "X-Forwarded-Proto": "https",
        })
        return 0 if ready(conn.getresponse(), sha) else 1
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
