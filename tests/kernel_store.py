"""Exercise an actual registry with the original builder ZIPs, including a bad tag."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
from engine_cache import fingerprint
from kernel_inputs import CACHE, digest, key, read_lock, verify_all
from kernel_store import LOCAL, MEDIA, registry, restore_archive, transfer
from oci.verified_kit import download_kit, select_kit


def check_inputs(target):
    compiler = {"cc": "first"}
    original = fingerprint(target, compiler)
    assert original != fingerprint(target, {"cc": "next"})
    host = {"windows": "windows/main.cpp", "linux": "linux/main.cpp", "android": "android/Browser.java"}
    for name, invalidate in [(host[target], False), ("README.md", False), ("ci/site-data.inc", True),
                             ("ci/install-oci.sh", False),
                             ("windows/v8-memory.cpp", target == "windows"),
                             ("core/attachment.hpp", True), ("ci/elf-network.sh", True)]:
        path = Path(name)
        saved = path.read_bytes()
        try:
            path.write_bytes(saved + b"\n")
            assert (original != fingerprint(target, compiler)) == invalidate, name
        finally:
            path.write_bytes(saved)
    assert original == fingerprint(target, compiler)
    print("Verified host, documentation, patch, header, network and toolchain cache decisions", target)


def expect_rejection(operation):
    try:
        operation()
    except ValueError as error:
        print("Correctly rejected", error, flush=True)
    else:
        raise AssertionError("Unexpected cache hit")


def prepare_kit(target, folder):
    # With a build ID, use exactly the ZIP selected for publication. A
    # source-built shard still exercises single-layer transport on first setup.
    if os.getenv("KIT_RUN"):
        return download_kit(target, os.environ["KIT_RUN"], folder)
    folder.mkdir()
    name = next(iter(read_lock(target))) + ".zip"
    shutil.copyfile(CACHE / name, folder / "kernel.zip")
    return fingerprint(target, {"cc": "test"}), {"kernel.zip": "sha256:" + digest(folder / "kernel.zip")}


def exercise(target, folder, tag, expected):
    registry(target, publish=True, local=True)
    shutil.rmtree(CACHE)
    registry(target, local=True)
    item = {"name": tag, "expired": False}
    other = "android" if target == "windows" else "windows"
    expect_rejection(lambda: select_kit(other, [item]))
    expect_rejection(lambda: select_kit(target, [item, item]))
    expect_rejection(lambda: select_kit(target, [dict(item, expired=True)]))
    transfer(tag, folder, expected, publish=True, local=True)
    shutil.rmtree(folder)
    expect_rejection(lambda: transfer(tag, folder, {"kernel.zip": "sha256:" + "f"*64}, local=True))
    assert not folder.exists()
    transfer(tag, folder, expected, local=True)
    name = next(iter(read_lock(target))) + ".zip"
    with (CACHE / name).open("ab") as damaged:
        damaged.write(b"unexpected")
    expect_rejection(lambda: verify_all(target))
    subprocess.run(["oras", "push", "--plain-http", "--artifact-type", MEDIA,
                    LOCAL + ":" + key(target), name + ":application/zip"], cwd=CACHE, check=True)
    shutil.rmtree(CACHE)
    expect_rejection(lambda: registry(target, local=True))
    assert not CACHE.exists(), "Untrusted layer was downloaded before manifest verification"
    print("Registry round trip and integrity checks passed for", target, flush=True)


target = sys.argv[1]
check_inputs(target)
restore_archive(target)
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp) / "kit"
    tag, expected = prepare_kit(target, folder)
    os.environ.pop("GH_TOKEN", None)
    config = Path(tmp) / "registry.yml"
    config.write_text(f"""version: 0.1
log:
  level: error
storage:
  filesystem:
    rootdirectory: {tmp}/data
http:
  addr: 127.0.0.1:5083
  debug:
    addr: 127.0.0.1:5093
""")
    server = subprocess.Popen(["registry", "serve", str(config)], env=dict(os.environ, OTEL_TRACES_EXPORTER="none"))
    try:
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Registry stopped before initialization")
            try:
                with urlopen("http://127.0.0.1:5083/v2/", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(0.1)
        else:
            raise TimeoutError("Registry did not start")
        exercise(target, folder, tag, expected)
    finally:
        server.terminate()
        server.wait(timeout=15)
