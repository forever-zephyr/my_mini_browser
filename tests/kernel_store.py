"""Exercise an actual registry with the original builder ZIPs, including a bad tag."""
from contextlib import chdir, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import engine_cache
import kernel_store
from engine_cache import fingerprint
from kernel_fingerprint import check_inputs
from kernel_inputs import CACHE, digest, key, read_lock, verify_all
from kernel_oci_edits import check_edit_routing
from kernel_store import registry, restore_archive, transfer
from kernel_tls import private_registry
from oci import receipts, verified_kit
from oci.verify_backup import verify_backup
from oci.verified_kit import download_kit, select_kit


def expect_rejection(operation):
    try:
        operation()
    except ValueError as error:
        print("Correctly rejected", error, flush=True)
    else:
        raise AssertionError("Unexpected cache hit")


def check_selected_build(target):
    # Two builds share a fingerprint but only the first ZIP was reviewed.
    # The import path must never use the global newest-receipt lookup.
    tag = fingerprint(target, {"cc": "test"})
    commit = "a" * 40
    workflow = "kernel" if target == "windows" else "relink"
    info = dict(id=41, path=f".github/workflows/{workflow}.yml", head_branch="main",
                head_repository={"full_name": os.environ["GITHUB_REPOSITORY"]},
                head_sha=commit, event="workflow_dispatch", status="completed", conclusion="success")
    verified_kit.verify_source(target, "41", info)
    for change in (dict(id=42), dict(path=".github/workflows/notices.yml"), dict(head_branch="other"),
                   dict(head_repository={"full_name": "other/repo"}), dict(event="push"),
                   dict(status="in_progress"), dict(conclusion="failure")):
        expect_rejection(lambda: verified_kit.verify_source(target, "41", dict(info, **change)))
    receipt = dict(tag=tag, baseline=key(target), run="41", commit=commit, sha256=sha256(b"first").hexdigest())
    item = dict(name="receipt-" + tag, expired=False, workflow_run=dict(id=41))
    kit = dict(item, name=tag)
    selected = {"runs/41": info, "runs/41/artifacts?per_page=100":
                {"artifacts": [item, kit]}}
    def download(artifact, path):
        path.write_bytes(json.dumps(receipt).encode() if artifact == item else b"first")
    with (tempfile.TemporaryDirectory() as tmp,
          patch.object(verified_kit, "api", side_effect=selected.__getitem__),
          patch.object(verified_kit, "read_pin", return_value=receipt),
          patch.object(verified_kit, "download", download)):
        assert download_kit(target, "pinned", Path(tmp)/"selected") == receipt
        assert download_kit(target, "41", Path(tmp)/"explicit") == receipt
        with patch.object(verified_kit, "read_pin", return_value=dict(receipt, sha256="c"*64)):
            expect_rejection(lambda: download_kit(target, "pinned", Path(tmp)/"changed"))
        # Even a byte-identical ZIP from another run must not be paired
        # with the selected run's receipt. Check both before any download.
        with patch.object(verified_kit, "download", side_effect=AssertionError("Unexpected download")):
            for artifact in (kit, item):
                for origin in (None, {}, dict(id=42)):
                    with patch.dict(artifact, workflow_run=origin):
                        expect_rejection(lambda: download_kit(target, "41", Path(tmp)/"other"))
            print("Rejected unbound and cross-run link kits and receipts before download", target, flush=True)
    def read(items):
        return verified_kit.read_build_receipt(target, "41", commit, tag, items)
    for items in ([], [item, item], [dict(item, expired=True)]):
        expect_rejection(lambda: read(items))
    for change in ({}, dict(run="42", sha256="c"*64), dict(commit="d"*40), dict(baseline="other"),
                   dict(tag="other"), dict(sha256="invalid")):
        row = dict(receipt, **change)
        with patch.object(verified_kit, "download", lambda _, path: path.write_text(json.dumps(row))):
            if change:
                expect_rejection(lambda: read([item]))
            else:
                assert read([item]) == receipt
    print("Verified build-specific receipt selection", target, flush=True)


def prepare_kit(target, folder):
    # With a build ID, use exactly the ZIP selected for publication. A
    # source-built shard still exercises single-layer transport on first setup.
    if os.getenv("KIT_RUN"):
        row = download_kit(target, os.environ["KIT_RUN"], folder)
        return row["tag"], row["sha256"], row
    folder.mkdir()
    name = next(iter(read_lock(target))) + ".zip"
    shutil.copyfile(CACHE / name, folder / "kernel.zip")
    return fingerprint(target, {"cc": "test"}), digest(folder / "kernel.zip"), None


def check_recovery(target, row):
    # Remove GitHub from the recovery path entirely. ORAS still transfers
    # the real ZIP over HTTPS, and the consumer checks its extracted members.
    tag = row["tag"]
    candidate = Path("candidate").resolve()
    candidate.mkdir()
    path = candidate / f"link-{target}.json"
    def save(record):
        path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="ascii")
    def different(value):
        return value[:-1] + ("1" if value[-1] == "0" else "0")
    def read_only(name, folder, expected, publish=False, local=False):
        assert not publish and not local
        transfer(name, folder, expected)
    # Both build paths must use the registry without writing or querying Actions.
    with (patch.object(receipts, "LOCKS", candidate),
          patch.object(engine_cache, "api", side_effect=AssertionError("Unexpected GitHub request")),
          patch.object(engine_cache, "transfer", read_only),
          patch.object(kernel_store, "transfer", read_only),
          patch.object(kernel_store, "api", side_effect=AssertionError("Unexpected GitHub request")),
          tempfile.TemporaryDirectory() as tmp, chdir(tmp)):
        assert receipts.pinned_receipt(target, tag) is None
        expect_rejection(lambda: verify_backup(target))
        save(dict(row, baseline=different(row["baseline"])))
        assert receipts.pinned_receipt(target, tag) is None
        save(dict(row, commit="invalid"))
        expect_rejection(lambda: receipts.read_pin(target))
        # Same tag suffix, wrong full SHA-256. No file may be extracted.
        save(dict(row, sha256=different(row["sha256"])))
        expect_rejection(lambda: engine_cache.load_kit(target, tag, "hub"))
        with (patch.object(engine_cache, "matching_receipts", return_value=[]) as lookup,
              redirect_stdout(StringIO()) as messages):
            assert not engine_cache.load_kit(target, tag, "auto")
            lookup.assert_called_once_with(target, tag)
            assert "trying Actions" in messages.getvalue()
        print("Rejected a bad digest and attempted Actions fallback", flush=True)
        assert not list(Path.cwd().iterdir())
        save(row)
        with patch.dict(os.environ, DOCKERHUB_TOKEN=""):
            expect_rejection(lambda: verify_backup(target))
        assert receipts.pinned_receipt(target, different(tag)) is None
        with patch.object(engine_cache, "matching_receipts", return_value=[]):
            assert not engine_cache.load_kit(target, tag, "archive")
        assert engine_cache.load_kit(target, tag, "auto")
        assert list(engine_cache.files(target))
        checked = verify_backup(target)
        assert checked == (row, len(read_lock(target)))
    print("Recovered verified link kit without GitHub artifacts", target, row["run"], flush=True)


def exercise(target, folder, tag, sha256, row):
    registry(target, publish=True)
    shutil.rmtree(CACHE)
    registry(target)
    item = {"name": tag, "expired": False, "workflow_run": {"id": 41}}
    other = "android" if target == "windows" else "windows"
    expect_rejection(lambda: select_kit(other, "41", [item]))
    expect_rejection(lambda: select_kit(target, "41", [item, item]))
    expect_rejection(lambda: select_kit(target, "41", [dict(item, expired=True)]))
    ref = receipts.kit_reference(tag, sha256)
    assert len(ref) <= 128
    assert ref != receipts.kit_reference(tag, "f"*64 if sha256[0] != "f" else "0"*64)
    expected = {"kernel.zip": "sha256:" + sha256}
    transfer(ref, folder, expected, publish=True)
    if row:
        check_edit_routing(target, folder, row)
    shutil.rmtree(folder)
    expect_rejection(lambda: transfer(ref, folder, {"kernel.zip": "sha256:" + "f"*64}))
    assert not folder.exists()
    if row:
        check_recovery(target, row)
    else:
        transfer(ref, folder, expected)
    name = next(iter(read_lock(target))) + ".zip"
    with (CACHE / name).open("ab") as damaged:
        damaged.write(b"unexpected")
    expect_rejection(lambda: verify_all(target))
    # Replace the temporary tag with an authenticated, incomplete inventory.
    with tempfile.TemporaryDirectory() as single:
        file = Path(single) / name
        shutil.move(CACHE / name, file)
        transfer(key(target), file.parent, {name: "sha256:" + digest(file)}, publish=True)
    shutil.rmtree(CACHE)
    expect_rejection(lambda: registry(target))
    assert not CACHE.exists(), "Untrusted layer was downloaded before manifest verification"
    print("Registry round trip and integrity checks passed for", target, flush=True)


target = sys.argv[1]
check_inputs(target)
check_selected_build(target)
restore_archive(target)
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp) / "kit"
    tag, sha256, row = prepare_kit(target, folder)
    os.environ.pop("GH_TOKEN", None)
    with private_registry(Path(tmp)):
        exercise(target, folder, tag, sha256, row)
