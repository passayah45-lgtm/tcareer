import unittest
from copy import deepcopy
from guard import check, check_production, JOBS, REPO, REPO_ID, OWNER_ID
from request_release import manifest, check_receipt, send
from datetime import datetime, timezone
from observe import observe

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

    def test_observer_is_bound_to_one_fresh_approved_run(self):
        user = dict(login=ENV["GITHUB_ACTOR"], id=OWNER_ID)
        policy = dict(type="required_reviewers", reviewers=[dict(type="User", reviewer=user)])
        target = dict(name="production", id=3, can_admins_bypass=False, protection_rules=[policy],
                      deployment_branch_policy=dict(protected_branches=False, custom_branch_policies=True))
        decision = dict(state="approved", user=user, environments=[dict(id=3, name="production")])
        repo = dict(full_name=REPO, id=REPO_ID)
        branch = dict(name="main", protected=True,
                      commit=dict(sha=SHA, url=f"https://api.github.com/repos/{REPO}/commits/{SHA}"))
        run = dict(id=42, run_attempt=1, path=".github/workflows/deploy.yml", event="workflow_dispatch",
                   head_branch="main", head_sha=SHA, status="completed", conclusion="success",
                   repository=repo, head_repository=repo, actor=user, triggering_actor=user,
                   created_at="2026-01-02T12:00:00Z")
        data = {"branches/main": branch, "actions/runs/42": run, "environments/production": target,
                "environments/production/deployment-branch-policies": dict(
                    total_count=1, branch_policies=[dict(type="branch", name="main")]),
                "actions/runs/42/approvals": [decision]}

        def get(path):
            return data[path] if path in data else self.api(path)

        now = datetime(2026, 1, 2, 12, 10, tzinfo=timezone.utc)
        self.assertEqual(observe("42", get, now), SHA)
        for obj, field, value in (
            (branch, "protected", False), (run, "run_attempt", 2), (run, "event", "pull_request"),
            (run, "head_sha", "b"*40), (run, "status", "queued"), (run, "path", "other.yml"),
            (user, "id", 99), (repo, "id", 99), (target, "can_admins_bypass", True),
            (user, "id", float(OWNER_ID)), (repo, "id", float(REPO_ID)),
            (data, "actions/runs/42/approvals", []), (decision, "state", "rejected"),
            (run, "created_at", "2026-01-02T11:40:00Z"), (run, "created_at", "2026-01-02T12:10:01Z"),
            (self.jobs[0], "conclusion", "skipped"),
        ):
            original = obj[field]
            obj[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                observe("42", get, now)
            obj[field] = original

        def changed(path):
            if path.endswith("/approvals"):
                branch["commit"] = dict(sha="b"*40, url=f"https://api.github.com/repos/{REPO}/commits/"+ "b"*40)
            return get(path)

        with self.assertRaises(ValueError):
            observe("42", changed, now)
        with self.assertRaises(ValueError):
            observe("42/../../", self.fail, now)

    def test_signed_plan_must_match_observed_images_and_guarded_fallback(self):
        from recovery import _check_plan, _canonical

        fields = ("backend_id", "frontend_id", "previous_backend", "previous_frontend",
                  "restore_image", "previous_settings", "migration_ledger")
        pins = {field: "sha256:" + digit*64 for field, digit in zip(fields, "1234567")}
        pins.update(commit=SHA, run="42", baseline="d"*40,
                    backend_manifest=ENV["BACKEND"], frontend_manifest=ENV["FRONTEND"])
        services = dict(web=pins["backend_id"], celery_worker=pins["backend_id"],
                        celery_beat=pins["backend_id"], frontend=pins["frontend_id"])
        plan = dict(scope="tcareer-app-only-v1", request=manifest(ENV), pins=pins,
                    services=services, migrations=[], restore_image=pins["restore_image"],
                    capture_image=pins["backend_id"], hold_on=True, payments_held=True,
                    payouts_held=True, explicit_google_role=True, trial_guard=True,
                    fallback=dict(services=services.copy(), settings=pins["previous_settings"],
                                  on_failure="fence"))
        raw, observed = _canonical(plan), _canonical(pins)
        _check_plan(raw, observed, SHA, "42")
        for path, value in (
            ("request.commit", "b"*40), ("request.run", "43"),
            ("request.images.frontend", plan["request"]["images"]["backend"]),
            ("services.celery_beat", pins["previous_backend"]), ("services.db", pins["backend_id"]),
            ("services.frontend", pins["previous_frontend"]), ("migrations", ["next"]),
            ("capture_image", ENV["BACKEND"]), ("restore_image", pins["backend_id"]),
            ("fallback.services.web", pins["previous_backend"]),
            ("fallback.services.frontend", pins["previous_frontend"]),
            ("fallback.settings", pins["migration_ledger"]), ("fallback.on_failure", "restart"),
            ("trial_guard", False), ("explicit_google_role", False), ("hold_on", 1),
            ("payments_held", False), ("payouts_held", False), ("unplanned", True),
        ):
            changed = deepcopy(plan)
            target = changed
            *parents, key = path.split(".")
            for parent in parents:
                target = target[parent]
            target[key] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                _check_plan(_canonical(changed), observed, SHA, "42")
        for field in pins:
            with self.subTest(pin=field), self.assertRaises(ValueError):
                _check_plan(raw, _canonical({**pins, field: "sha256:" + "8"*64}), SHA, "42")
        for delta in (dict(commit="f"*40), dict(run="43"), dict(baseline=SHA),
                      dict(previous_backend=pins["backend_id"]), dict(previous_settings="latest"),
                      dict(migration_ledger="sha256:" + "0"*64)):
            bad = {**pins, **delta}
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                _check_plan(_canonical(dict(plan, pins=bad)), _canonical(bad), SHA, "42")
        with self.assertRaises(ValueError):
            _check_plan(b'{"hold_on":false,' + raw[1:], observed, SHA, "42")

    def test_restore_evidence(self):
        import json
        from recovery import _validate, NAMESPACE

        data = dict(scope=NAMESPACE, repository=REPO, commit=SHA, run="42", plan_sha256="e"*64,
                    database=dict(captured_at=9900, receipt_sha256="a"*64),
                    photos=dict(captured_at=9000, receipt_sha256="b"*64), completed_at=9990,
                    isolated_database=True, isolated_media=True, ledger_match=True, indexes_valid=True,
                    independent_storage=True, rollback_rehearsed=True, teardown_complete=True)

        def check_data(value):
            _validate(json.dumps(value, sort_keys=True, separators=(",", ":")).encode(),
                      SHA, "42", "e"*64, 10000)

        check_data(data)
        for obj, field, bad in (
            (data, "run", "43"), (data, "commit", "b"*40), (data, "plan_sha256", "c"*64),
            (data, "completed_at", 10001), (data, "completed_at", True),
            (data["database"], "captured_at", 6400), (data["photos"], "captured_at", -4400),
            (data["photos"], "captured_at", 9991), (data["photos"], "receipt_sha256", "a"*64),
            (data, "isolated_media", 1), (data, "rollback_rehearsed", False),
            (data, "independent_storage", False), (data, "teardown_complete", False),
        ):
            original = obj[field]
            obj[field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_data(data)
            obj[field] = original

    def test_s3_receipts_bound_to_signed_capture(self):
        import hashlib
        import json
        from recovery import _check_receipt

        captured = int(datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc).timestamp())
        for kind, ext, minimum, maximum in (
                ("database", "gpg", 129, 33 * 1024**2), ("photos", "tcb", 469, 64 * 1024**2)):
            key = f"encrypted/{kind}/v1/20260102T030405Z.{ext}"
            entry = dict(key=key, version="v.123-456", sha256="a"*64, size=minimum)
            raw = json.dumps(entry).encode()
            proof = dict(captured_at=captured, receipt_sha256=hashlib.sha256(raw).hexdigest())
            self.assertEqual(_check_receipt(raw, kind, proof), entry["sha256"])
            with self.assertRaises(ValueError):
                _check_receipt(raw, kind, dict(proof, captured_at=captured + 1))
            with self.assertRaises(ValueError):
                _check_receipt(raw, kind, dict(proof, receipt_sha256="b"*64))
            with self.assertRaises(ValueError):
                _check_receipt(raw, "photos" if kind == "database" else "database", proof)
            invalid = [b"{}", b'{"version":"other",' + raw[1:]]
            for change in (dict(size=minimum-1), dict(size=maximum+1), dict(size=True),
                           dict(key=key.replace("/v1/", "/v2/")), dict(version="null"),
                           dict(version=""), dict(version=None), dict(version="v\n"),
                           dict(sha256="0"*64), dict(sha256="x"*64), dict(extra=True)):
                invalid.append(json.dumps({**entry, **change}).encode())
            for bad in invalid:
                # Even a matching signed hash must not admit malformed metadata.
                with self.assertRaises(ValueError):
                    _check_receipt(bad, kind, dict(proof, receipt_sha256=hashlib.sha256(bad).hexdigest()))

    def test_independent_restore_signature(self):
        import subprocess
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from recovery import _verify, NAMESPACE

        with TemporaryDirectory() as tmp:
            key = Path(tmp) / "synthetic"
            signers = Path(tmp) / "signers"
            evidence = Path(tmp) / "test"
            signature = Path(tmp) / "test.sig"
            evidence.write_bytes(b"synthetic")
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)],
                           check=True, capture_output=True)
            pub = key.with_suffix(".pub").read_text()
            signers.write_text("recovery " + pub)
            subprocess.run(["ssh-keygen", "-Y", "sign", "-n", NAMESPACE, "-f", str(key),
                            str(evidence)], check=True, capture_output=True)
            _verify(evidence.read_bytes(), signature, signers)
            with self.assertRaises(ValueError):
                _verify(b"changed", signature, signers)
            signers.write_text("release " + pub)
            with self.assertRaises(ValueError):
                _verify(evidence.read_bytes(), signature, signers)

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
