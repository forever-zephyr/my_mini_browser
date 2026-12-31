"""Exercise prepare() against real link kits and baselines in the disposable TLS registry."""
from contextlib import chdir
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest.mock import patch

import engine_cache
import kernel_store
from kernel_inputs import CACHE, read_lock, verify_all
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
    kernel_store.transfer(ref, folder, {"kernel.zip": "sha256:" + row["sha256"]}, publish=True)
    host = Path({"windows": "windows/main.cpp", "linux": "linux/main.cpp",
                 "android": "android/Browser.java"}[target])
    other = Path("ci/android_page_trust.py" if target == "windows" else "ci/windows_keyboard.py")
    engine = Path({"windows": "ci/windows_keyboard.py", "linux": "ci/elf_revision.py",
                   "android": "ci/android_page_trust.py"}[target])

    for scenario in ("pinned", "discovered", "engine"):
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
                    pin.write_text(json.dumps(fixture), encoding="ascii")
                assert engine_cache.fingerprint(target, tools) == original
                edits = {host: host.read_bytes() + b"\n// edited host\n",
                         other: other.read_bytes() + b"\n# edited another platform\n"}
                if scenario == "engine":
                    edits[engine] = engine.read_bytes() + b"\n# edited kernel patch\n"
                for path, data in edits.items():
                    path.write_bytes(data)
                tag = engine_cache.fingerprint(target, tools)
                hit = scenario != "engine"
                assert (tag == original) == hit
                output = root / "selection.txt"
                # Only the result of the Actions receipt lookup is simulated.
                # No Actions ZIP or original source fallback is permitted.
                records = [fixture] if scenario == "discovered" else []
                with (patch.dict(os.environ, GITHUB_OUTPUT=str(output)),
                      patch.object(receipts, "LOCKS", locks),
                      patch.object(engine_cache, "toolchain", return_value=tools),
                      patch.object(engine_cache, "matching_receipts", return_value=records) as lookup,
                      patch.object(engine_cache, "api", side_effect=AssertionError("Unexpected Actions kit")),
                      patch.object(kernel_store, "api", side_effect=AssertionError("Unexpected Actions archive")),
                      patch.object(kernel_store, "fetch", side_effect=AssertionError("Unexpected source fallback")),
                      patch.object(engine_cache, "transfer", wraps=kernel_store.transfer) as kit,
                      patch.object(kernel_store, "transfer", wraps=kernel_store.transfer) as baseline):
                    engine_cache.prepare(target, "auto")
                if scenario == "pinned":
                    lookup.assert_not_called()
                else:
                    lookup.assert_called_once_with(target, tag)
                assert output.read_text().splitlines() == ["tag=" + tag, "hit=" + str(hit).lower()]
                assert all(path.read_bytes() == data for path, data in edits.items())
                assert engine_cache.fingerprint(target, tools) == tag
                adapted = Path("combined/boundary-0.obj" if target == "windows" else "kernel20.a")
                if hit:
                    baseline.assert_not_called()
                    kit.assert_called_once()
                    assert kit.call_args.args[0] == ref and not CACHE.exists()
                    assert adapted in list(engine_cache.files(target))
                    result = "link kit only"
                else:
                    kit.assert_not_called()
                    baseline.assert_called_once()
                    assert baseline.call_args.args[0] == row["baseline"] and not adapted.exists()
                    verify_all(target)
                    assert Path("net/SHA256SUMS").stat().st_size > 0
                    result = f"{len(read_lock(target))} baseline ZIPs only"
                print("Verified OCI auto routing", target, scenario, result, "edits preserved", flush=True)
