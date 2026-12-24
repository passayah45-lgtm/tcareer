"""Verify the exact protected push and its required jobs, never a PR check on a different tree."""
import json
import os
import re
import subprocess
import sys

REPO = "passayah45-lgtm/tcareer"
JOBS = {
    "Run backend tests",
    "Backend lint",
    "Frontend install, build, lint, and type check",
    "Security scan",
}


def api(path):
    raw = subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"], timeout=30)
    return json.loads(raw)


def require(ok):
    if not ok:
        raise ValueError("Release identity, approval or CI mismatch. No release permitted.")


def check(sha, env, get=api):
    require(re.fullmatch("[0-9a-f]{40}", sha) and sha == env["GITHUB_SHA"])
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main")
    require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_REF_PROTECTED"] == "true")
    require(env["GITHUB_ACTOR"] == env["GITHUB_TRIGGERING_ACTOR"] == REPO.split("/")[0])
    require(env["GITHUB_RUN_ATTEMPT"] == "1")
    require(get("commits/main")["sha"] == sha)
    runs = get(f"actions/workflows/ci.yml/runs?event=push&branch=main&head_sha={sha}&per_page=1")
    require(runs["workflow_runs"])
    run = runs["workflow_runs"][0]
    require(run["head_sha"] == sha and run["head_branch"] == "main" and run["event"] == "push")
    require(run["head_repository"]["full_name"] == REPO and run["conclusion"] == "success")
    require(run["path"] == ".github/workflows/ci.yml" and run["status"] == "completed")
    jobs = get(f"actions/runs/{int(run['id'])}/jobs?filter=latest&per_page=100")
    require(len(jobs["jobs"]) == jobs["total_count"])
    names = [job["name"] for job in jobs["jobs"]]
    require(all(names.count(name) == 1 for name in JOBS))
    for job in jobs["jobs"]:
        require(job["head_sha"] == sha and job["conclusion"] == "success" and job["status"] == "completed")
    return run["id"]


if __name__ == "__main__":
    print("Verified main CI:", check(sys.argv[1], os.environ))
