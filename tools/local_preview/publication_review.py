"""Offline triage, not a secret clearance. Never persist matches, only locations."""
import csv
import os
from pathlib import Path
import re
import subprocess

from upgrade_inventory import CLUSTER, MAIN, PATTERN, PRIVATE, ROOT
from release_artifact import runtime


RULES = {
    "provider or private key": re.compile(PATTERN.encode()),
    "credential URI": re.compile(rb"(?i)(?:postgres(?:ql)?|redis|amqps?|https?)://[^/\s:@]+:[^\s/@]+@"),
    "assigned literal": re.compile(
        rb"""(?i)\b(?:password|passwd|api_key|access_key|client_secret|secret_key|signing_key|access_token)['"]?\s*[:=]\s*['"][^'"\r\n]{6,}['"]"""
    ),
    "bearer": re.compile(rb"(?i)bearer\s+[a-z0-9_\-.]{25,}"),
    "token": re.compile(rb"eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}"),
}
SENSITIVE = re.compile(r"(^|/)(?:\.netrc|\.npmrc|id_rsa|id_ed25519|[^/]*\.(?:zip|tar|gz|bak|sqlite|db|har|kdbx|ovpn))$", re.I)


def raw(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def inspect(name, read, report):
    if PRIVATE.search(name) or SENSITIVE.search(name):
        report("private path", 0)
        return
    data = read()
    if b"\x00" in data:
        report("binary review", 0)
        return
    for rule, pattern in RULES.items():
        for match in pattern.finditer(data):
            report(rule, data.count(b"\n", 0, match.start()) + 1)


def main():
    out = Path(os.environ["TCAREER_EVIDENCE_DIR"]).resolve()
    if out.parent != CLUSTER.parent / "evidence":
        raise SystemExit("Use the D: development wrapper")
    files = raw("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0")
    history = raw("rev-list", "--objects", MAIN+"..HEAD").decode().splitlines()
    count = blobs = 0
    with (out/"publication.csv").open("x", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["source", "path", "rule", "line"])
        for name in filter(None, files):
            path = ROOT/name
            if not path.exists() and not path.is_symlink():
                continue
            if path.resolve() != path or not path.is_file():
                writer.writerow(["worktree", name, "nonregular", 0])
                continue
            count += 1
            source = "runtime" if runtime(name) else "repository"
            inspect(name, path.read_bytes, lambda rule, line: writer.writerow([source, name, rule, line]))
        ids = [row.partition(" ")[0] for row in history]
        kinds = subprocess.check_output(["git", "cat-file", "--batch-check=%(objecttype)"],
                                        cwd=ROOT, input=("\n".join(ids)+"\n").encode()).splitlines()
        for row, kind in zip(history, kinds, strict=True):
            if kind != b"blob":
                continue
            oid, _, name = row.partition(" ")
            blobs += 1
            inspect(name, lambda: raw("cat-file", "blob", oid),
                    lambda rule, line: writer.writerow([oid[:12], name, rule, line]))
    print("Tracked and untracked files:", count, "outgoing blobs:", blobs)


if __name__ == "__main__":
    main()
