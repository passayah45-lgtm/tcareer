"""Verify the exact protected push and its required jobs, never a PR check on a different tree."""
import json
import os
import re
import subprocess
import sys

REPO = "passayah45-lgtm/tcareer"
REPO_ID = 1298468496
OWNER_ID = 230819386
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


def check_production(env, *, approved, get=api):
    # A job naming 'production' is not evidence that anyone approved it.
    owner = REPO.split("/")[0]
    target = get("environments/production")
    require(target["name"] == "production" and target["can_admins_bypass"] is False)
    require(type(target["id"]) is int and target["id"] > 0)
    require(target["deployment_branch_policy"] == {
        "protected_branches": False, "custom_branch_policies": True,
    })
    rules = get("environments/production/deployment-branch-policies")
    require(rules["total_count"] == len(rules["branch_policies"]) == 1)
    branch = rules["branch_policies"][0]
    require(branch["name"] == "main" and branch["type"] == "branch")
    reviews = [rule for rule in target["protection_rules"] if rule["type"] == "required_reviewers"]
    require(len(reviews) == 1)
    reviewers = reviews[0]["reviewers"]
    require(len(reviewers) == 1 and reviewers[0]["type"] == "User")
    reviewer = reviewers[0]["reviewer"]
    require(reviewer["login"] == owner and type(reviewer["id"]) is int and reviewer["id"] == OWNER_ID)
    if not approved:
        return
    run = env["GITHUB_RUN_ID"]
    require(re.fullmatch("[1-9][0-9]{0,19}", run))
    records = get(f"actions/runs/{run}/approvals")
    require(len(records) == 1)
    record = records[0]
    require(record["state"] == "approved")
    require(record["user"]["login"] == owner and type(record["user"]["id"]) is int
            and record["user"]["id"] == OWNER_ID)
    require(len(record["environments"]) == 1)
    decision = record["environments"][0]
    require(decision["id"] == target["id"] and decision["name"] == target["name"])


def check(sha, env, get=api):
    require(re.fullmatch("[0-9a-f]{40}", sha) and sha == env["GITHUB_SHA"])
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main")
    require(env.get("GITHUB_REPOSITORY_ID") == str(REPO_ID))
    require(env.get("GITHUB_REPOSITORY_OWNER_ID") == env.get("GITHUB_ACTOR_ID") == str(OWNER_ID))
    require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_REF_PROTECTED"] == "true")
    require(env["GITHUB_ACTOR"] == env["GITHUB_TRIGGERING_ACTOR"] == REPO.split("/")[0])
    require(env["GITHUB_RUN_ATTEMPT"] == "1")
    return check_push(sha, get)


def check_push(sha, get):
    require(re.fullmatch("[0-9a-f]{40}", sha))
    require(get("commits/main")["sha"] == sha)
    runs = get(f"actions/workflows/ci.yml/runs?event=push&branch=main&head_sha={sha}&per_page=1")
    require(runs["workflow_runs"])
    run = runs["workflow_runs"][0]
    require(run["head_sha"] == sha and run["head_branch"] == "main" and run["event"] == "push")
    require(run["head_repository"]["full_name"] == REPO and run["conclusion"] == "success")
    require(type(run["head_repository"].get("id")) is int and run["head_repository"]["id"] == REPO_ID)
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
    require(sys.argv[2] in ("verify", "release", "approved"))
    if sys.argv[2] != "verify":
        check_production(os.environ, approved=sys.argv[2] == "approved")
