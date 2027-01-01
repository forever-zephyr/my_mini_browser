"""Exercise Actions cache selection, forced rebuilds and damaged downloads."""
from contextlib import chdir
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import engine_cache
import kernel_store
from engine_cache import files, fingerprint, toolchain
from kernel_fingerprint import edit_shared_limit
from kernel_inputs import CACHE, read_lock, verify_all


def reject_damaged_kit(target, tag):
    # Damage only the downloaded inner ZIP, after the normal Actions transport
    # check. Its central directory is still readable, so extraction would work
    # if the separate receipt check were ever removed or moved too late.
    download = engine_cache.download
    changed = []

    def damage(item, path):
        download(item, path)
        if path.name == "kernel.zip":
            assert item["name"] == tag
            with path.open("ab") as stream:
                stream.write(b"CI integrity check")
            changed.append(item["id"])

    with (TemporaryDirectory() as tmp, chdir(tmp),
          patch.object(engine_cache, "download", damage)):
        try:
            engine_cache.load_kit(target, tag, "auto")
        except ValueError as error:
            assert str(error) == "Link inputs failed the independent receipt check", error
        else:
            raise AssertionError("A damaged ZIP must fail the build")
        assert len(changed) == 1 and not list(Path.cwd().iterdir()), changed
    print("Rejected damaged link kit before extraction", target, flush=True)


def prepare_with_missing_latest(target, tag, output):
    # Prepend a successful build whose ZIP was deleted early. Keep the real
    # receipt search, download, digest checks and extraction for the next run.
    api, download = engine_cache.api, engine_cache.download
    run = os.environ["GITHUB_RUN_ID"]
    fixture = dict(tag=tag, run=run, commit=os.environ["GITHUB_SHA"],
                   sha256="0"*64, baseline=engine_cache.key(target))
    item = dict(name="receipt-"+tag, expired=False, workflow_run=dict(id=int(run)))
    workflow = "kernel" if target == "windows" else "relink"
    reads = []

    def overlay(path, *args):
        if path == "runs/"+run:
            return dict(id=int(run), head_sha=fixture["commit"], status="completed", conclusion="success",
                        head_branch="main", event="workflow_dispatch", path=f".github/workflows/{workflow}.yml",
                        head_repository=dict(full_name=os.environ["GITHUB_REPOSITORY"]))
        if path == f"runs/{run}/artifacts?per_page=100":
            return dict(artifacts=[item])
        data = api(path, *args)
        if path.startswith("artifacts?name=receipt-"+tag+"&"):
            data["artifacts"].insert(0, item)
        return data

    def record(artifact, path):
        if artifact is item:
            path.write_text(json.dumps(fixture), encoding="ascii")
        else:
            download(artifact, path)
        reads.append((str(artifact["workflow_run"]["id"]), path.name))

    with (patch.dict(os.environ, GITHUB_OUTPUT=str(output)),
          patch.object(engine_cache, "api", overlay), patch.object(engine_cache, "download", record),
          patch.object(engine_cache, "restore", side_effect=AssertionError("Overlooked a retained matching kit"))):
        engine_cache.prepare(target, "archive")
    assert reads[0] == (run, engine_cache.RECEIPT.name) and reads[-1][1] == "kernel.zip", reads
    chosen = reads[-1][0]
    assert chosen != run and (chosen, engine_cache.RECEIPT.name) in reads, reads
    print("Recovered an earlier matching kit with its own receipt", target, chosen, flush=True)


def prepare_after_expiry(target, tag, output):
    # Receipts live for 90 days, but their ZIPs only live for 14. Change the
    # returned expiry flag in memory. Never modify or delete an Actions artifact.
    api = engine_cache.api
    expired = set()

    def age_kit(path, *args):
        if path.startswith("artifacts/"):
            assert path not in expired, "Attempted to download an expired link kit"
        data = api(path, *args)
        if path.startswith("runs/") and "/artifacts?" in path:
            items = data["artifacts"]
            assert any(i["name"] == "receipt-" + tag and not i["expired"] for i in items)
            for item in items:
                if item["name"] == tag and not item["expired"]:
                    expired.add(f"artifacts/{item['id']}/zip")
                    item["expired"] = True
        return data

    with (patch.dict(os.environ, GITHUB_OUTPUT=str(output)),
          patch.object(engine_cache, "api", age_kit),
          patch.object(kernel_store, "fetch", side_effect=AssertionError("Expected the retained baseline"))):
        engine_cache.prepare(target, "auto")
    assert expired, "Expected a live link kit and its independent receipt"
    print("Simulated kit expiry with a matching fingerprint and a live receipt", target, flush=True)


def prepare_without_receipt(target, tag, output):
    # The preceding host case proved there is a live matching ZIP. Hide only
    # its independent Actions receipts, as if they had been deleted early.
    # A checked-in pin is for OCI recovery and cannot replace that check here.
    api = engine_cache.api
    hidden = []

    def hide_receipts(path, *args):
        assert path.startswith("artifacts?name=receipt-" + tag + "&"), path
        data = api(path, *args)
        for item in data["artifacts"]:
            if item["name"] == "receipt-" + tag and not item["expired"]:
                hidden.append(item["id"])
                item["expired"] = True
        return data

    with (patch.dict(os.environ, GITHUB_OUTPUT=str(output)),
          patch.object(engine_cache, "api", hide_receipts),
          patch.object(engine_cache, "transfer", side_effect=AssertionError("Unexpected OCI lookup")),
          patch.object(kernel_store, "fetch", side_effect=AssertionError("Expected the retained baseline"))):
        engine_cache.prepare(target, "archive")
    assert hidden, "Expected a live Actions receipt before simulating its loss"
    print("Skipped a matching kit without a live Actions receipt", target, flush=True)


def verify(target):
    assert os.environ["GITHUB_ACTIONS"] == "true" and not os.getenv("DOCKERHUB_TOKEN")
    host = {"linux": "linux/main.cpp", "windows": "windows/main.cpp", "android": "android/Browser.java"}[target]
    tools = toolchain(target)
    original = fingerprint(target, tools)
    baseline = read_lock(target)
    marker = os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
    reject_damaged_kit(target, original)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as report:
        print("\n- Damaged download · The independent receipt rejected the ZIP before extraction.", file=report)
    for scenario in ("host", "previous", "engine", "shared", "reverted", "expired", "no-receipt", "forced"):
        hit = scenario in ("host", "previous", "reverted")
        mode = {"forced": "rebuild", "no-receipt": "archive", "previous": "archive"}.get(scenario, "auto")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("ci", "core", ".github/workflows", Path(host).parent):
                shutil.copytree(folder, root / folder, ignore=shutil.ignore_patterns("__pycache__"))
            with chdir(root):
                assert fingerprint(target, tools) == original
                # Host edits must survive all restoration paths.
                edits = [Path(host), Path("core/site_files.cpp")]
                if target == "windows":
                    edits.extend(Path("windows") / name for name in ("page_access.hpp", "channel.hpp", "renderer.inc"))
                if target == "android":
                    edits.extend(Path("android") / name for name in
                                 ("host.cpp", "cookie-channel.inc", "channel-io.inc", "storage-channel.inc",
                                  "PageService.java", "Pages.java", "page_probe.hpp",
                                  "UploadSelection.java", "AndroidManifest.xml"))
                # Also change an unrelated platform's patch on every path.
                edits.append(Path("ci/android_page_trust.py" if target == "windows" else "ci/windows_keyboard.py"))
                if scenario in ("engine", "reverted"):
                    engine = Path({"windows": "ci/windows_keyboard.py", "linux": "ci/elf_revision.py",
                                   "android": "ci/android_shared_memory.py"}[target])
                    saved = engine.read_bytes()
                    edits.append(engine)
                expected = {}
                for edit in edits:
                    comment = f"Cache selection check {marker}"
                    if edit.suffix == ".xml":
                        comment = f"<!-- {comment} -->"
                    else:
                        comment = ("# " if edit.suffix == ".py" else "// ") + comment
                    data = edit.read_bytes() + f"\n{comment}\n".encode()
                    edit.write_bytes(data)
                    expected[edit] = data
                if scenario == "shared":
                    header = edit_shared_limit(target, tools)
                    expected[header] = header.read_bytes()
                    edits.append(header)
                if scenario == "reverted":
                    changed = fingerprint(target, tools)
                    assert changed != original
                    engine.write_bytes(saved)
                    expected[engine] = saved
                    print("Reverted only the kernel patch", engine, changed, "back to", original, flush=True)
                tag = fingerprint(target, tools)
                assert (tag == original) == (scenario not in ("engine", "shared")), edits
                names = ", ".join(map(str, edits))
                print("Testing", mode, "after editing", names, "expected hit", hit, flush=True)
                output = root / "selection.txt"
                if scenario == "previous":
                    prepare_with_missing_latest(target, tag, output)
                elif scenario == "expired":
                    prepare_after_expiry(target, tag, output)
                elif scenario == "no-receipt":
                    prepare_without_receipt(target, tag, output)
                elif scenario == "forced":
                    # The host case restored this exact fingerprint.
                    # A forced rebuild must skip the lookup, even on a hit.
                    with (patch.dict(os.environ, GITHUB_OUTPUT=str(output)),
                          patch.object(engine_cache, "load_kit", side_effect=AssertionError("Unexpected link kit lookup")),
                          patch.object(kernel_store, "fetch", side_effect=AssertionError("Expected the retained baseline"))):
                        engine_cache.prepare(target, mode)
                    print("Forced rebuild bypassed the available link kit", target, flush=True)
                else:
                    subprocess.run([sys.executable, "ci/engine_cache.py", "prepare", target, "--mode", mode],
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
                    case = {"previous": "latest ZIP missing, earlier pair retained",
                            "shared": "shared limit changed at identical size and modification time",
                            "reverted": "kernel patch reverted, host and other platform edits retained",
                            "expired": "simulated kit expiry", "no-receipt": "no live Actions receipt",
                            "forced": "forced rebuild"}.get(scenario, scenario + " edits")
                    print(f"\n- {case} · `{names}` · `hit={str(hit).lower()}` · {result}. All edits preserved.", file=report)


if __name__ == "__main__":
    verify(sys.argv[1])
