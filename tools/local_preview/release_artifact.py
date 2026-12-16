"""Make a deterministic *local* runtime archive, not a git publication or deployment."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from upgrade_inventory import git, MIG, PRIVATE, PATTERN, ROOT, CLUSTER


def runtime(p):
    path = Path(p)
    if (PRIVATE.search(p) or "tests" in path.parts or
            path.name.startswith(("test_", "conftest.", "seed_", "reset_")) or
            path.name in {"tests.py", "recruiter_demo.py", "test.py", "development.py"}):
        return False
    if p.startswith(("backend/apps/", "backend/services/", "backend/common/", "backend/config/",
                     "backend/tasks/", "backend/templates/")):
        return path.suffix in {".py", ".html", ".js", ".css", ".csv"}
    if p.startswith(("frontend/src/", "frontend/classroom/", "frontend/public/")):
        return path.suffix in {".tsx", ".ts", ".mjs", ".json", ".css"} or path.name == ".gitkeep"
    return p in {
        "backend/Dockerfile", "backend/manage.py", "backend/.dockerignore",
        "backend/requirements/linux-production.lock", "backend/requirements/production.txt",
        "backend/requirements/base.txt", "backend/requirements/classroom.txt",
        "frontend/package-lock.json", "frontend/package.json", "frontend/next-env.d.ts",
        "frontend/tsconfig.json", "frontend/postcss.config.js", "frontend/tailwind.config.ts",
        "frontend/next.config.js", "frontend/Dockerfile", "frontend/.dockerignore",
        "tools/classroom/Dockerfile", "tools/classroom/media-origins.mjs",
        "tools/classroom/boundary.mjs", "tools/classroom/presenter.mjs",
        "deploy/upgrade/sync.Dockerfile",
    }


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify(path, manifest):
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != sorted(manifest):
            raise ValueError("Unexpected file list")
        for name, digest in manifest.items():
            if sha(archive.read(name)) != digest:
                raise ValueError("Content mismatch: " + name)


def main():
    out = Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve()
    if out.parent != CLUSTER.parent / "evidence":
        raise RuntimeError("D: evidence directory required")
    paths = sorted(set(git("ls-files", "--cached", "--others", "--exclude-standard")))
    entries, excluded = {}, []
    secret = re.compile(PATTERN + r"""|(?i:\b(?:password|api_key|access_key|client_secret|secret_key)\s*[:=]\s*['"][^'"\r\n]{6,}['"])""")
    for p in paths:
        if not runtime(p):
            excluded.append(p)
            continue
        src = ROOT / p
        if src.resolve() != src or not src.is_file():
            raise ValueError("Review nonregular input: " + p)
        raw = src.read_bytes()
        text = raw.decode("utf-8-sig")
        if secret.search(text) or "classroom.example.test" in text or "\0" in text:
            raise ValueError("Review flagged path (no value emitted): " + p)
        entries[p] = raw
    if len([p for p in entries if MIG.fullmatch(p)]) != 135:
        raise ValueError("Review application migrations")
    if any(not p.endswith(".py") for p in entries if "/migrations/" in p):
        raise ValueError("Unexpected migration input")
    for p in ("backend/manage.py", "backend/requirements/linux-production.lock", "frontend/package-lock.json",
              "frontend/package.json", "backend/config/settings/production.py", "backend/config/urls.py"):
        if p not in entries:
            raise ValueError("Missing: " + p)
    target = out / "runtime-source.zip"
    with ZipFile(target, "x") as archive:
        for p, raw in entries.items():
            info = ZipInfo(p)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, raw, compress_type=ZIP_DEFLATED)
    manifest = {p: sha(data) for p, data in entries.items()}
    verify(target, manifest)
    try:
        verify(target, {**manifest, "backend/manage.py": "0"*64})
    except ValueError as exc:
        if "Content mismatch" not in str(exc):
            raise
    else:
        raise RuntimeError("Altered hash accepted")
    report = dict(sha256=sha(target.read_bytes()), files=manifest, excluded=excluded)
    with (out / "runtime-source.json").open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(out, len(entries), "verified", len(excluded), "excluded", report["sha256"])


if __name__ == "__main__":
    main()
