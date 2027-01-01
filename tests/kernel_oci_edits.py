"""Exercise prepare() against real link kits and baselines in the disposable TLS registry."""
from contextlib import chdir, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import engine_cache
import kernel_store
from kernel_fingerprint import edit_shared_limit
from kernel_inputs import CACHE, digest, read_lock, verify_all
from kernel_store import transfer
from oci import receipts


def check_edit_routing(target, folder, row):
    # All three registry jobs run on Linux. Use a test-only toolchain identity
    # here. The native runner checks the actual compiler in kernel_downloads.py.
    assert kernel_store.HUB == kernel_store.LOCAL
    tools = {"cc": "loopback-routing-fixture"}
    original = engine_cache.fingerprint(target, tools)
    assert original != row["tag"]
    fixture = dict(row, tag=original)
    ref = receipts.kit_reference(original, row["sha256"])
    host = Path({"windows": "windows/main.cpp", "linux": "linux/main.cpp",
                 "android": "android/Browser.java"}[target])
    other = Path("ci/android_page_trust.py" if target == "windows" else "ci/windows_keyboard.py")
    engine = Path({"windows": "ci/windows_keyboard.py", "linux": "ci/elf_revision.py",
                   "android": "ci/android_shared_memory.py"}[target])

    edited_tag = None
    # Exercise one test tag before it exists, with a different ZIP, and
    # finally with the reviewed ZIP. Never touch the original build's tag.
    for scenario in ("missing", "mismatch", "pinned", "discovered", "stale-pin", "compiler",
                     "engine", "engine-hub", "engine-cached", "shared", "reverted", "forced"):
        mode = {"forced": "rebuild", "engine-hub": "hub"}.get(scenario, "auto")
        build_tools = {"cc": "next-compiler"} if scenario == "compiler" else tools
        if scenario == "mismatch":
            with TemporaryDirectory() as wrong:
                sample = Path(wrong) / "kernel.zip"
                shutil.copyfile(CACHE / (next(iter(read_lock(target))) + ".zip"), sample)
                checksum = digest(sample)
                assert checksum != row["sha256"]
                kernel_store.transfer(ref, sample.parent, {"kernel.zip": "sha256:" + checksum}, publish=True)
        elif scenario == "pinned":
            kernel_store.transfer(ref, folder, {"kernel.zip": "sha256:" + row["sha256"]}, publish=True)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in ("ci", "core", ".github/workflows", host.parent):
                shutil.copytree(directory, root / directory, ignore=shutil.ignore_patterns("__pycache__"))
            with chdir(root):
                # Never change the candidate receipt used for review or upload.
                locks = root / "ci/inputs"
                pin = locks / f"link-{target}.json"
                if scenario == "discovered":
                    pin.unlink(missing_ok=True)
                else:
                    # Both tags exist and point to the same real ZIP. A stale
                    # pin must not win even when its contents would pass every
                    # digest check. read_kit below asserts the exact tag used.
                    record = row if scenario == "stale-pin" else fixture
                    pin.write_text(json.dumps(record), encoding="ascii")
                assert engine_cache.fingerprint(target, tools) == original
                edits = {}
                if scenario != "compiler":
                    edits[host] = host.read_bytes() + b"\n// edited host\n"
                    edits[other] = other.read_bytes() + b"\n# edited another platform\n"
                for path, data in edits.items():
                    path.write_bytes(data)
                assert engine_cache.fingerprint(target, tools) == original
                if scenario in ("engine", "engine-hub", "engine-cached", "reverted"):
                    # Reverting just the kernel patch should recover the old
                    # link kit even though the host and another port changed.
                    saved = engine.read_bytes()
                    engine.write_bytes(saved + b"\n# edited kernel patch\n")
                    assert engine_cache.fingerprint(target, tools) != original
                    if scenario == "reverted":
                        engine.write_bytes(saved)
                    edits[engine] = engine.read_bytes()
                if scenario == "shared":
                    header = edit_shared_limit(target, tools)
                    edits[header] = header.read_bytes()
                tag = engine_cache.fingerprint(target, build_tools)
                changed = scenario in ("engine", "engine-hub", "engine-cached", "shared", "compiler")
                hit = scenario in ("pinned", "discovered", "stale-pin", "engine-cached", "reverted")
                assert (tag != original) == changed
                expected_ref = receipts.kit_reference(tag, row["sha256"])
                if scenario == "engine":
                    edited_tag = tag
                if scenario in ("engine-hub", "engine-cached"):
                    assert tag == edited_tag and expected_ref != ref
                if scenario == "engine-cached":
                    # Model an earlier build of the edited source. Only the
                    # temporary registry sees this test tag. Use identical
                    # payloads so a digest check alone cannot hide a stale hit.
                    kernel_store.transfer(expected_ref, folder, {"kernel.zip": "sha256:" + row["sha256"]},
                                          publish=True)
                output = root / "selection.txt"
                rejected = []

                def read_kit(name, destination, expected):
                    assert name == expected_ref and expected == {"kernel.zip": "sha256:" + row["sha256"]}
                    try:
                        # Keep the kit probe out of the baseline call counter.
                        transfer(name, destination, expected)
                    except subprocess.CalledProcessError as error:
                        assert error.cmd[:3] == ["oras", "manifest", "fetch"]
                        assert error.cmd[-1] == kernel_store.LOCAL + ":" + expected_ref
                        assert any(reason in error.stderr.lower() for reason in
                                   (b"not found", b"manifest unknown", b"manifest_unknown", b"404")), error.stderr
                        assert not destination.exists()
                        rejected.append("missing")
                        raise
                    except ValueError as error:
                        assert str(error) == "OCI layers do not match the repository lock"
                        assert not destination.exists()
                        rejected.append("mismatch")
                        raise

                # Use fixture compiler identities and receipt lookup results.
                # No Actions ZIP or original source fallback is permitted.
                records = [dict(fixture, tag=tag)] if scenario in ("discovered", "stale-pin", "engine-cached") else []
                with (patch.dict(os.environ, GITHUB_OUTPUT=str(output)),
                      patch.object(receipts, "LOCKS", locks),
                      patch.object(engine_cache, "toolchain", return_value=build_tools),
                      patch.object(engine_cache, "matching_receipts", return_value=records) as lookup,
                      patch.object(engine_cache, "api", side_effect=AssertionError("Unexpected Actions kit")),
                      patch.object(kernel_store, "api", side_effect=AssertionError("Unexpected Actions archive")),
                      patch.object(kernel_store, "fetch", side_effect=AssertionError("Unexpected source fallback")),
                      patch.object(engine_cache, "load_kit", wraps=engine_cache.load_kit) as load,
                      patch.object(engine_cache, "transfer", side_effect=read_kit) as kit,
                      patch.object(kernel_store, "transfer", wraps=kernel_store.transfer) as baseline,
                      redirect_stdout(StringIO()) as log):
                    if scenario == "stale-pin":
                        assert receipts.read_pin(target) == row and row["tag"] != tag
                    engine_cache.prepare(target, mode)
                for line in log.getvalue().splitlines():
                    if not line.startswith("::warning::"):
                        print(line)
                assert rejected == ([scenario] if scenario in ("missing", "mismatch") else [])
                if mode == "rebuild":
                    load.assert_not_called()
                else:
                    load.assert_called_once_with(target, tag, mode)
                assert kit.call_count == int(hit or scenario in ("missing", "mismatch"))
                if scenario in ("pinned", "reverted", "forced"):
                    lookup.assert_not_called()
                else:
                    lookup.assert_called_once_with(target, tag)
                assert output.read_text().splitlines() == ["tag=" + tag, "hit=" + str(hit).lower()]
                assert all(path.read_bytes() == data for path, data in edits.items())
                assert engine_cache.fingerprint(target, build_tools) == tag
                adapted = Path("combined/boundary-0.obj" if target == "windows" else "kernel20.a")
                if hit:
                    baseline.assert_not_called()
                    assert not CACHE.exists()
                    assert adapted in list(engine_cache.files(target))
                    result = "link kit only"
                else:
                    baseline.assert_called_once()
                    assert baseline.call_args.args[0] == row["baseline"] and not adapted.exists()
                    verify_all(target)
                    assert Path("net/SHA256SUMS").stat().st_size > 0
                    result = f"{len(read_lock(target))} baseline ZIPs only"
                print(f"Verified OCI {mode} routing", target, scenario, result, "edits preserved", flush=True)
