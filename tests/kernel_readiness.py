"""Boundary checks for the read-only Actions preflight. Live lookup follows in CI."""
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import engine_cache
import kernel_store
from oci import readiness


class PrivateRepository(unittest.TestCase):
    """Exercise the normal transport gate without network access or real credentials."""
    owner = "foreverzephyr"
    repo = "my-mini-browser-kernel"

    def setUp(self):
        self.enterContext(patch.dict(os.environ, GITHUB_REF="refs/heads/main",
                                     GITHUB_EVENT_NAME="workflow_dispatch",
                                     DOCKERHUB_USERNAME=self.owner, DOCKERHUB_TOKEN="fixture-only"))
        self.http = self.enterContext(patch.object(kernel_store.urllib.request, "urlopen"))
        self.oras = self.enterContext(patch.object(kernel_store.subprocess, "run",
                                                   side_effect=AssertionError("Unexpected registry command")))

    def attempt(self):
        kernel_store.transfer("test", Path("unused"), {}, publish=True)

    def test_reject_before_login(self):
        for change in (dict(GITHUB_REF="refs/heads/other"), dict(GITHUB_EVENT_NAME="push"),
                       dict(DOCKERHUB_USERNAME="other"), dict(DOCKERHUB_TOKEN="")):
            with self.subTest(change=change), patch.dict(os.environ, change), self.assertRaises(ValueError):
                self.attempt()
        self.http.assert_not_called()
        self.oras.assert_not_called()

    def replies(self, **changes):
        metadata = dict(namespace=self.owner, name=self.repo, is_private=True)
        metadata.update(changes)
        return [BytesIO(b'{"access_token":"fixture-response"}'), BytesIO(json.dumps(metadata).encode())]

    def test_reject_unconfirmed_repository_before_oras(self):
        for change in (dict(is_private=False), dict(is_private="true"), dict(is_private=None),
                       dict(namespace="other"), dict(name="other")):
            self.http.side_effect = self.replies(**change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "already exist and be private"):
                self.attempt()
        self.http.side_effect = [self.replies()[0], HTTPError("fixture", 404, "missing", {}, None)]
        with self.assertRaises(HTTPError):
            self.attempt()
        self.oras.assert_not_called()

    def test_check_exact_private_destination(self):
        self.http.side_effect = self.replies()
        kernel_store.check_private(self.owner, "fixture-only")
        login, lookup = [call.args[0] for call in self.http.call_args_list]
        self.assertEqual((login.get_method(), login.full_url), ("POST", "https://hub.docker.com/v2/auth/token"))
        self.assertEqual((lookup.get_method(), lookup.full_url),
                         ("GET", f"https://hub.docker.com/v2/namespaces/{self.owner}/repositories/{self.repo}"))
        self.assertEqual(lookup.get_header("Authorization"), "Bearer fixture-response")
        self.assertEqual(kernel_store.HUB, f"docker.io/{self.owner}/{self.repo}")
        self.oras.assert_not_called()


class Readiness(unittest.TestCase):
    def setUp(self):
        self.tag = "link-linux-" + "b" * 64
        self.pin = dict(run="41", tag=self.tag, commit="a" * 40, sha256="c" * 64)
        self.latest = dict(self.pin, run="42", sha256="d" * 64)
        self.expired = set()
        self.archive = self.item("43", "baseline")

    def item(self, run, name):
        return dict(name=name, workflow_run=dict(id=int(run)), expires_at="2027-02-01T00:00:00Z",
                    expired=(run, name) in self.expired)

    def api(self, path):
        _, run, *suffix = path.split("/")
        self.assertIn(run, ("41", "42"))
        if suffix:
            self.assertEqual(suffix, ["artifacts?per_page=100"])
            return dict(artifacts=[self.item(run, self.tag), self.item(run, "receipt-" + self.tag)])
        return dict(id=int(run), head_sha=self.pin["commit"], path=".github/workflows/relink.yml",
                    head_branch="main", head_repository=dict(full_name="test/repo"),
                    event="workflow_dispatch", status="completed", conclusion="success")

    def report(self, changed=False, wrong=False, older=False):
        def receipt(target, run, commit, tag, items):
            return self.latest if wrong or run == "42" else self.pin
        tag = self.tag[:-1] + "f" if changed else self.tag
        rows = [] if changed else [self.latest]
        if older:
            rows.append(self.pin)
        with (patch.dict(os.environ, GITHUB_REPOSITORY="test/repo"),
              patch.object(readiness, "toolchain", return_value={}),
              patch.object(readiness, "fingerprint", return_value=tag),
              patch.object(readiness, "read_pin", return_value=self.pin),
              patch.object(readiness, "matching_receipts", return_value=rows),
              patch.object(readiness, "find_archive", return_value=self.archive),
              patch.object(readiness, "api", side_effect=self.api),
              patch.object(readiness, "read_build_receipt", side_effect=receipt)):
            return readiness.report("linux")

    def test_newer_build_does_not_replace_reviewed_build(self):
        report = self.report()
        self.assertIn("Reuse the matching link kit", report)
        self.assertIn("Current fingerprint · link kit | [42]", report)
        self.assertIn("Reviewed build · link kit | [41]", report)
        self.assertIn("Baseline archive | [43]", report)
        self.assertIn("Use `linux_build=pinned` (reviewed run `41`)", report)
        with self.assertRaises(ValueError):
            self.report(wrong=True)

    def test_default_route_depends_on_configuration_and_pin(self):
        with patch.dict(os.environ, HUB_CONFIGURED="false", PUBLISH_ENABLED="false"):
            report = self.report()
            self.assertIn("Skip Docker Hub", report)
            self.assertNotIn("would fail publication", report)
            os.environ["PUBLISH_ENABLED"] = "true"
            self.assertIn("would fail publication", self.report())
            os.environ["HUB_CONFIGURED"] = "true"
            self.assertIn("Try the reviewed private link kit first", self.report())
            self.assertIn("Look up the current fingerprint in Actions", self.report(changed=True))

    def test_changed_fingerprint_does_not_block_import_of_reviewed_kit(self):
        report = self.report(changed=True)
        self.assertIn("Recompile", report)
        self.assertIn("does not match", report)
        self.assertIn("`pinned` · present", report)
        self.assertIn("Run `cache_mode=rebuild`", report)
        self.assertNotIn("linux_build=pinned", report)

    def test_import_current_build_instead_of_stale_pin(self):
        tag = self.tag[:-1] + "f"
        reviewed = (self.item("41", self.tag), self.item("41", "receipt-" + self.tag))
        current = (self.item("42", tag), self.item("42", "receipt-" + tag))
        hint = readiness.import_hint("linux", tag, reviewed, current, self.archive)
        self.assertIn("linux_build=42", hint)
        self.assertNotIn("pinned", hint)
        self.assertIn("cache_mode=rebuild", readiness.import_hint(
            "linux", tag, reviewed, (current[0], None), self.archive))

    def test_expired_kit_and_missing_baseline(self):
        self.expired.add(("42", self.tag))
        self.assertIn("Recompile", self.report())
        self.archive = None
        report = self.report()
        self.assertIn("No matching kit", report)
        self.assertIn("`pinned` · incomplete", report)
        self.assertIn("Restore the baseline archive", report)

    def test_earlier_retained_pair_survives_latest_kit_loss(self):
        self.expired.add(("42", self.tag))
        self.archive = None
        report = self.report(older=True)
        self.assertIn("Reuse the matching link kit", report)
        self.assertIn("Current fingerprint · link kit | [41]", report)
        self.assertIn("Current fingerprint · receipt | [41]", report)
        self.expired.add(("41", "receipt-" + self.tag))
        report = self.report(older=True)
        self.assertIn("No matching kit", report)
        self.assertIn("Current fingerprint · receipt | [42]", report)
        self.assertIn("Current fingerprint · link kit | Unavailable", report)

    def test_only_successful_builds_can_supply_a_matching_receipt(self):
        name = "receipt-" + self.tag
        newest, older = self.item("42", name), self.item("41", name)
        row = dict(self.pin, baseline=engine_cache.key("linux"))

        def download(item, path):
            self.assertIs(item, older)
            path.write_text(json.dumps(row), encoding="ascii")

        for status, conclusion in (("in_progress", None), ("completed", "failure"), ("completed", "cancelled")):
            runs = {"artifacts?name=" + name + "&per_page=100": {"artifacts": [newest, older]},
                    "runs/42": dict(self.api("runs/42"), status=status, conclusion=conclusion),
                    "runs/41": self.api("runs/41")}
            with (self.subTest(status=status, conclusion=conclusion),
                  patch.dict(os.environ, GITHUB_REPOSITORY="test/repo"),
                  patch.object(engine_cache, "api", side_effect=runs.__getitem__),
                  patch.object(engine_cache, "download", side_effect=download) as read):
                self.assertEqual(list(engine_cache.matching_receipts("linux", self.tag)), [row])
                read.assert_called_once()

    def test_reject_inconsistent_kit_before_download_or_fallback(self):
        current = self.item("42", self.tag)
        for items in ([self.item("41", self.tag)], [current, current]):
            with (self.subTest(items=items),
                  patch.object(engine_cache, "matching_receipts", return_value=[self.latest, self.pin]),
                  patch.object(engine_cache, "api", return_value=dict(artifacts=items)) as lookup,
                  patch.object(engine_cache, "download") as download):
                with self.assertRaisesRegex(ValueError, "Inconsistent link input artifacts"):
                    engine_cache.load_kit("linux", self.tag, "archive")
                lookup.assert_called_once_with("runs/42/artifacts?per_page=100")
                download.assert_not_called()

    def test_preflight_checks_both_artifact_origins_before_download(self):
        info = self.api("runs/42")
        for name in (self.tag, "receipt-" + self.tag):
            for origin in (None, {}, dict(id=41)):
                response = self.api("runs/42/artifacts?per_page=100")
                item, = [a for a in response["artifacts"] if a["name"] == name]
                item["workflow_run"] = origin
                with (self.subTest(name=name, origin=origin),
                      patch.dict(os.environ, GITHUB_REPOSITORY="test/repo"),
                      patch.object(readiness, "api", side_effect=[info, response]),
                      patch("oci.verified_kit.download") as download):
                    with self.assertRaisesRegex(ValueError, "does not belong to build 42"):
                        readiness.retained_pair("linux", self.latest)
                    download.assert_not_called()

    def test_one_registry_attempt_when_multiple_archives_are_missing(self):
        with (patch.dict(os.environ, DOCKERHUB_TOKEN="fixture-only"),
              patch.object(engine_cache, "pinned_receipt", return_value=None),
              patch.object(engine_cache, "matching_receipts", return_value=[self.latest, self.pin]),
              patch.object(engine_cache, "pull_kit", return_value=False) as pull,
              patch.object(engine_cache, "api", return_value=dict(artifacts=[])) as lookup):
            self.assertFalse(engine_cache.load_kit("linux", self.tag, "auto"))
            pull.assert_called_once()
            self.assertEqual(pull.call_args.args[0], self.latest)
            self.assertEqual([call.args[0] for call in lookup.call_args_list],
                             ["runs/42/artifacts?per_page=100", "runs/41/artifacts?per_page=100"])

    def test_expired_review_receipt_does_not_block_current_build(self):
        self.expired.add(("41", "receipt-" + self.tag))
        report = self.report()
        self.assertIn("Reuse the matching link kit", report)
        self.assertIn("Reviewed build · receipt | Unavailable", report)
        self.assertIn("`pinned` · incomplete", report)
        self.assertIn("Verify `linux_build=42`", report)

    def test_prefer_longest_retained_successful_baseline(self):
        name = "kernel-inputs-" + kernel_store.key("linux")
        def archive(run, day):
            return dict(self.item(run, name), expires_at=f"2027-02-{day:02}T00:00:00Z")
        runs = [archive(49, 1), archive(47, 4), archive(48, 2), archive(46, 3)]
        runs[1]["expired"] = True
        def lookup(path):
            if path.startswith("artifacts?"):
                return dict(artifacts=runs)
            self.assertIn(path, ("runs/46", "runs/48"))
            return dict(path=".github/workflows/kernel-inputs.yml", head_repository=dict(full_name="test/repo"),
                        head_branch="main", event="workflow_dispatch",
                        conclusion="failure" if path == "runs/46" else "success")
        with (patch.dict(os.environ, GITHUB_REPOSITORY="test/repo"),
              patch.object(kernel_store, "api", side_effect=lookup)):
            self.assertEqual(kernel_store.find_archive("linux"), runs[2])
            runs.clear()
            self.assertIsNone(kernel_store.find_archive("linux"))


if __name__ == "__main__":
    unittest.main()
