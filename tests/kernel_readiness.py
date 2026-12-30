"""Boundary checks for the read-only Actions preflight. Live lookup follows in CI."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import kernel_store
from oci import readiness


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

    def report(self, changed=False, wrong=False):
        def receipt(target, run, commit, tag, items):
            return self.latest if wrong or run == "42" else self.pin
        tag = self.tag[:-1] + "f" if changed else self.tag
        with (patch.dict(os.environ, GITHUB_REPOSITORY="test/repo"),
              patch.object(readiness, "toolchain", return_value={}),
              patch.object(readiness, "fingerprint", return_value=tag),
              patch.object(readiness, "read_pin", return_value=self.pin),
              patch.object(readiness, "find_receipt", return_value=None if changed else self.latest),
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
