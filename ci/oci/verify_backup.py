"""Restore a reviewed kit and its baseline on a clean runner without Actions artifacts."""
from contextlib import chdir
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine_cache
import kernel_store
from kernel_inputs import read_lock, verify_all
from oci.receipts import read_pin


def verify_backup(target):
    pin = read_pin(target)
    if not pin:
        raise ValueError(f"No reviewed link kit for the current {target} baseline")
    if not os.getenv("DOCKERHUB_TOKEN"):
        raise ValueError("Set DOCKERHUB_TOKEN in Actions secrets before checking Docker Hub")
    with TemporaryDirectory() as folder, chdir(folder):
        # Use the build's strict restore paths. A kit hit alone would normally
        # skip the baseline, which must also survive the next source change.
        if not engine_cache.load_kit(target, pin["tag"], "hub"):
            raise ValueError(f"Missing reviewed {target} kit")
        kernel_store.restore(target, "hub")
        verify_all(target)
    count = len(read_lock(target))
    print("Verified independent backup", target, pin["run"], count, "baseline ZIPs", flush=True)
    return pin, count


if __name__ == "__main__":
    target = sys.argv[1]
    pin, count = verify_backup(target)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as report:
        print(f"### {target} · Docker Hub", file=report)
        print(f"Restored build `{pin['run']}` and verified all {count} original ZIPs.\n", file=report)
        print(f"- Link kit `{pin['tag']}`", file=report)
        print(f"- ZIP SHA-256 `{pin['sha256']}`", file=report)
        print(f"- Baseline `{pin['baseline']}`", file=report)
