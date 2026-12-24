import unittest
from copy import deepcopy
from guard import check, JOBS, REPO
from request_release import manifest, check_receipt, send

SHA = "a" * 40
ENV = dict(GITHUB_SHA=SHA, GITHUB_REPOSITORY=REPO, GITHUB_REF="refs/heads/main",
           GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF_PROTECTED="true",
           GITHUB_ACTOR=REPO.split("/")[0], GITHUB_TRIGGERING_ACTOR=REPO.split("/")[0],
           GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID="42", ENABLED="true",
           BACKEND="sha256:" + "a" * 64, FRONTEND="sha256:" + "b" * 64)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.run_data = dict(id=7, head_sha=SHA, head_branch="main", event="push",
                             head_repository={"full_name": REPO}, status="completed",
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
