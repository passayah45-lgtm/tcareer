"""Outbound-only eligibility observer. No shell, deployment credentials or write API."""
import http.client
import json
import re
import sys
from datetime import datetime, timezone

from guard import OWNER_ID, REPO, REPO_ID, check_production, check_push, require
from recovery import check_recovery

MAX_REPLY = 1_048_576


def github(path):
    require(re.fullmatch(r"[A-Za-z0-9/_?=&.\-]+", path) and ".." not in path)
    client = http.client.HTTPSConnection("api.github.com", timeout=12)
    try:
        client.request("GET", f"/repos/{REPO}/{path}", headers={
            "User-Agent": "T-Career-release-observer",
            "Accept": "application/vnd.github+json",
            "Cache-Control": "no-cache",
        })
        response = client.getresponse()
        require(response.status == 200 and response.getheader("Content-Type", "").startswith("application/json"))
        data = response.read(MAX_REPLY + 1)
        require(len(data) <= MAX_REPLY)
        return json.loads(data)
    finally:
        client.close()


def protected_head(get):
    branch = get("branches/main")
    require(branch["name"] == "main" and branch["protected"] is True)
    sha = branch["commit"]["sha"]
    require(re.fullmatch("[a-f0-9]{40}", sha))
    require(branch["commit"]["url"] == f"https://api.github.com/repos/{REPO}/commits/{sha}")
    return sha


def observe(run_id, get=github, now=None):
    require(re.fullmatch("[1-9][0-9]{0,19}", run_id))
    sha = protected_head(get)
    run = get(f"actions/runs/{run_id}")
    require(str(run["id"]) == run_id and run["run_attempt"] == 1)
    require(run["path"] == ".github/workflows/deploy.yml" and run["event"] == "workflow_dispatch")
    require(run["head_branch"] == "main" and run["head_sha"] == sha)
    require(run["status"] == "completed" and run["conclusion"] == "success")
    for key in ("repository", "head_repository"):
        require(type(run[key]["id"]) is int and run[key]["id"] == REPO_ID and run[key]["full_name"] == REPO)
    for key in ("actor", "triggering_actor"):
        require(type(run[key]["id"]) is int and run[key]["id"] == OWNER_ID and run[key]["login"] == REPO.split("/")[0])
    started = datetime.strptime(run["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    require(0 <= ((now or datetime.now(timezone.utc)) - started).total_seconds() < 1800)
    check_push(sha, get)
    check_production({"GITHUB_RUN_ID": run_id}, approved=True, get=get)
    require(protected_head(get) == sha)
    # An observed run is not a pending release request or a rollback authorization.
    return sha


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--head"]:
            print("PROTECTED_HEAD_ONLY", protected_head(github))
        elif len(sys.argv) == 3 and sys.argv[1] == "--recovery":
            sha = observe(sys.argv[2])
            check_recovery(sha, sys.argv[2])
            require(protected_head(github) == sha)
            print("RECOVERY_EVIDENCE_ONLY", sha)
        else:
            require(len(sys.argv) == 2)
            print("OBSERVED_ONLY", observe(sys.argv[1]))
    except Exception:
        raise SystemExit("HOLD: observation not verified; no release action.") from None
