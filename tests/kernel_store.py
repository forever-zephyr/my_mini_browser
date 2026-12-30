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


def exercise(target):
    registry(target, publish=True, local=True)
    shutil.rmtree(CACHE)
    registry(target, local=True)
    name = next(iter(read_lock(target))) + ".zip"
    # Exercise the single-layer transfer used for compiled link inputs too.
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "kit"
        folder.mkdir()
        shutil.copyfile(CACHE / name, folder / "kernel.zip")
        expected = {"kernel.zip": "sha256:" + digest(folder / "kernel.zip")}
        tag = fingerprint(target, {"cc": "test"})
        transfer(tag, folder, expected, publish=True, local=True)
        shutil.rmtree(folder)
        expect_rejection(lambda: transfer(tag, folder, {"kernel.zip": "sha256:" + "f"*64}, local=True))
        assert not folder.exists()
        transfer(tag, folder, expected, local=True)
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
os.environ.pop("GH_TOKEN", None)
with tempfile.TemporaryDirectory() as tmp:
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
        exercise(target)
    finally:
        server.terminate()
        server.wait(timeout=15)
