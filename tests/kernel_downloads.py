"""Exercise the production Actions cache selector with two independent checkouts."""
from contextlib import chdir
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
from engine_cache import files, fingerprint, toolchain
from kernel_inputs import CACHE, read_lock, verify_all


def verify(target):
    assert os.environ["GITHUB_ACTIONS"] == "true" and not os.getenv("DOCKERHUB_TOKEN")
    host = {"linux": "linux/main.cpp", "windows": "windows/main.cpp", "android": "android/Browser.java"}[target]
    tools = toolchain(target)
    original = fingerprint(target, tools)
    baseline = read_lock(target)
    marker = os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
    for hit in (True, False):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("ci", "core", ".github/workflows", Path(host).parent):
                shutil.copytree(folder, root / folder, ignore=shutil.ignore_patterns("__pycache__"))
            with chdir(root):
                assert fingerprint(target, tools) == original
                # Both checkouts contain current host edits. They must survive
                # both restoration paths, including a simultaneous engine edit.
                edits = [Path(host), Path("core/site_files.cpp")]
                if target == "windows":
                    edits.append(Path("windows/page_access.hpp"))
                if target == "android":
                    edits.extend((Path("android/host.cpp"), Path("android/PageService.java")))
                if not hit:
                    edits.append(Path("ci/android_page_trust.py" if target == "android" else "ci/file_picker.py"))
                expected = {}
                for edit in edits:
                    comment = "#" if edit.suffix == ".py" else "//"
                    data = edit.read_bytes() + f"\n{comment} Cache selection check {marker}\n".encode()
                    edit.write_bytes(data)
                    expected[edit] = data
                tag = fingerprint(target, tools)
                assert (tag == original) == hit, edits
                names = ", ".join(map(str, edits))
                print("Testing auto after editing", names, "expected hit", hit, flush=True)
                output = root / "selection.txt"
                subprocess.run([sys.executable, "ci/engine_cache.py", "prepare", target, "--mode", "auto"],
                               env=dict(os.environ, GITHUB_OUTPUT=str(output)), check=True, timeout=480)
                lines = output.read_text(encoding="utf-8").splitlines()
                assert lines == ["tag=" + tag, "hit=" + str(hit).lower()], (edits, lines)
                for edit, data in expected.items():
                    assert edit.read_bytes() == data, f"Cache restore overwrote {edit}"
                assert fingerprint(target, tools) == tag
                print("All edited files preserved byte-for-byte after restore:", names, flush=True)
                assert Path("net/SHA256SUMS").stat().st_size > 0
                adapted = Path("combined/boundary-0.obj" if target == "windows" else "kernel20.a")
                if hit:
                    assert not CACHE.exists() and adapted.stat().st_size > 0
                    members = list(files(target))
                    assert adapted in members and Path("net/SHA256SUMS") in members
                    result = f"Reused {len(members)} verified link inputs without downloading a baseline"
                else:
                    assert not adapted.exists()
                    verify_all(target)
                    if target == "windows":
                        for name in baseline:
                            if not name.startswith("net-"):
                                assert any((Path("fetched") / name).iterdir()), name
                    else:
                        assert Path("tree.tar.zst").is_file() and Path("libminiv8.a").is_file()
                        assert all(Path(f"kernel{i}.a").is_file() for i in range(20))
                    result = f"Prepared a rebuild from {len(baseline)} verified baseline ZIPs"
                print(result, flush=True)
                with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as report:
                    print(f"\n- `{names}` · `hit={str(hit).lower()}` · {result}. All edits preserved.", file=report)


if __name__ == "__main__":
    verify(sys.argv[1])
