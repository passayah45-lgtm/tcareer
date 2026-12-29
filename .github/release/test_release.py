import unittest
from copy import deepcopy
from guard import check, check_production, JOBS, REPO, REPO_ID, OWNER_ID
from request_release import manifest, check_receipt, send

SHA = "a" * 40
ENV = dict(GITHUB_SHA=SHA, GITHUB_REPOSITORY=REPO, GITHUB_REF="refs/heads/main",
           GITHUB_REPOSITORY_ID=str(REPO_ID), GITHUB_REPOSITORY_OWNER_ID=str(OWNER_ID),
           GITHUB_ACTOR_ID=str(OWNER_ID),
           GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF_PROTECTED="true",
           GITHUB_ACTOR=REPO.split("/")[0], GITHUB_TRIGGERING_ACTOR=REPO.split("/")[0],
           GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID="42", ENABLED="true",
           BACKEND="sha256:" + "a" * 64, FRONTEND="sha256:" + "b" * 64)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.run_data = dict(id=7, head_sha=SHA, head_branch="main", event="push",
                             head_repository={"full_name": REPO, "id": REPO_ID}, status="completed",
                             conclusion="success", path=".github/workflows/ci.yml")
        self.jobs = [dict(name=name, head_sha=SHA, status="completed", conclusion="success") for name in JOBS]

    def api(self, path):
        if path == "commits/main":
            return {"sha": SHA}
        if path.startswith("actions/workflows/ci.yml/runs?"):
            return {"workflow_runs": [self.run_data]}
        if path.startswith("actions/runs/7/jobs?"):
            return {"total_count": len(self.jobs), "jobs": self.jobs}
        self.fail("Unexpected endpoint")

    def test_exact_push(self):
        self.assertEqual(check(SHA, ENV, self.api), 7)
        for key in ("GITHUB_SHA", "GITHUB_REPOSITORY", "GITHUB_REF", "GITHUB_EVENT_NAME",
                    "GITHUB_REF_PROTECTED", "GITHUB_ACTOR", "GITHUB_TRIGGERING_ACTOR", "GITHUB_RUN_ATTEMPT"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check(SHA, {**ENV, key: "different"}, self.api)
        with self.assertRaises(ValueError):
            check("d"*40, {**ENV, "GITHUB_SHA": "d"*40}, self.api)

    def test_matching_names_do_not_replace_pinned_ids(self):
        for field in ("GITHUB_ACTOR_ID", "GITHUB_REPOSITORY_ID", "GITHUB_REPOSITORY_OWNER_ID"):
            altered = ENV.copy()
            altered.pop(field)
            for candidate in (altered, {**ENV, field: "123"}):
                with self.subTest(field=field), self.assertRaises(ValueError):
                    check(SHA, candidate, self.api)
        for wrong_id in (REPO_ID + 1, str(REPO_ID), None):
            self.run_data["head_repository"]["id"] = wrong_id
            with self.assertRaises(ValueError):
                check(SHA, ENV, self.api)

    def test_no_substitutions(self):
        for key in ("head_sha", "head_branch", "event", "status", "conclusion", "path"):
            original = self.run_data[key]
            self.run_data[key] = "wrong"
            with self.subTest(key=key), self.assertRaises(ValueError):
                check(SHA, ENV, self.api)
            self.run_data[key] = original
        self.jobs[0]["conclusion"] = "skipped"
        with self.assertRaises(ValueError):
            check(SHA, ENV, self.api)
        self.jobs.pop(0)
        with self.assertRaises(ValueError):
            check(SHA, ENV, self.api)

    def test_production_policy_and_approval(self):
        user = dict(login=ENV["GITHUB_ACTOR"], id=OWNER_ID)
        reviewer = dict(type="User", reviewer=user)
        rule = dict(type="required_reviewers", reviewers=[reviewer])
        production = dict(name="production", id=3, can_admins_bypass=False,
                          deployment_branch_policy=dict(protected_branches=False, custom_branch_policies=True),
                          protection_rules=[rule])
        policies = dict(total_count=1, branch_policies=[dict(type="branch", name="main")])
        approval = dict(state="approved", user=user.copy(), environments=[dict(id=3, name="production")])
        data = {"environments/production": production,
                "environments/production/deployment-branch-policies": policies}
        check_production(ENV, approved=False, get=data.__getitem__)
        data["actions/runs/42/approvals"] = [approval]
        check_production(ENV, approved=True, get=data.__getitem__)
        # Consistent policy and approval from a different account are still insufficient.
        user["id"] = approval["user"]["id"] = OWNER_ID + 1
        for approved in (False, True):
            with self.assertRaises(ValueError):
                check_production(ENV, approved=approved, get=data.__getitem__)
        user["id"] = approval["user"]["id"] = OWNER_ID
        for obj, field, value in (
            (production, "can_admins_bypass", True), (production, "protection_rules", []),
            (production, "deployment_branch_policy", None), (policies, "total_count", 2),
            (policies["branch_policies"][0], "type", "tag"), (policies["branch_policies"][0], "name", "*"),
            (rule, "reviewers", []), (reviewer, "type", "Team"), (user, "login", "other"),
            (approval, "state", "rejected"), (approval["user"], "id", 12),
            (approval["environments"][0], "id", 4), (approval["environments"][0], "name", "test"),
            (data, "actions/runs/42/approvals", []), (data, "actions/runs/42/approvals", [approval, approval]),
        ):
            original = obj[field]
            obj[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_production(ENV, approved=True, get=data.__getitem__)
            obj[field] = original

    def test_no_implicit_switch(self):
        for delta in ({"ENABLED": ""}, {"GITHUB_RUN_ID": "1;command"}, {"BACKEND": "latest"},
                      {"FRONTEND": ENV["BACKEND"]}, {"FRONTEND": ENV["FRONTEND"] + "\n"}):
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                manifest({**ENV, **delta})
        with self.assertRaises(ValueError):
            send({**ENV, "RELEASE_HOST": "example.test", "RELEASE_PIN": "untrusted"})

    def test_no_false_success(self):
        import json
        request = manifest(ENV)
        result = dict(status="LIVE_OK", request=deepcopy(request), main_verified=True,
                      attestations_verified=True, restore_verified=True, capture_verified=True,
                      rollback_verified=True, migrations_verified=True, hold_on=True,
                      payments_held=True, payouts_held=True, health_verified=True, identity_verified=True)
        check_receipt(request, json.dumps(result))
        for key in result:
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_receipt(request, json.dumps({**result, key: False}))
        result["request"]["run"] = "43"
        with self.assertRaises(ValueError):
            check_receipt(request, json.dumps(result))


if __name__ == "__main__":
    unittest.main()
