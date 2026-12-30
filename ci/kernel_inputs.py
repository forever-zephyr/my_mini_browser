"""Resolve the exact source-built ZIPs used by the validated kernel baseline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from zipfile import ZipFile

TARGETS = ("windows", "linux", "android")
ROOT = Path(__file__).resolve().parent
CACHE = Path("kernel-inputs")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_lock(target):
    if target not in TARGETS:
        raise ValueError(target)
    if target == "windows":
        names = {f"kernel-part-{i}" for i in range(20)} | {f"v8-part-{i}" for i in range(12)}
        names.update(("v8-snapshot-x64", "icu71-data", "net-windows-x64", "mb132-thunks-x64"))
    else:
        names = {f"kernel-{target}-{i}" for i in range(20)}
        names.update(("kernel-tree", "elf-fonts", f"libminiv8-{target}", f"net-{target}"))
    with (ROOT / "inputs" / f"{target}.tsv").open(encoding="ascii", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    actual = {row["name"]: row for row in rows}
    if set(actual) != names or len(rows) != len(names):
        raise ValueError(f"Unexpected kernel inventory for {target}")
    for row in rows:
        for field, pattern in (("run", r"\d+"), ("artifact", r"\d+"), ("workflow", "[a-z][a-z0-9-]*"),
                               ("commit", "[0-9a-f]{40}"), ("sha256", "[0-9a-f]{64}")):
            if not re.fullmatch(pattern, row[field]):
                raise ValueError(f"Invalid {field} for {row['name']}")
    return actual


def key(target):
    # Canonicalize newlines across the Windows and Linux checkouts.
    data = json.dumps(read_lock(target), sort_keys=True, separators=(",", ":"))
    return f"{target}-v1-" + hashlib.sha256(data.encode("ascii")).hexdigest()


def api(path, output=None):
    repo = os.environ["GITHUB_REPOSITORY"]
    cmd = ["gh", "api", f"repos/{repo}/actions/{path}"]
    for attempt in range(3):
        try:
            if output is None:
                return json.loads(subprocess.check_output(cmd, timeout=60))
            with output.open("wb") as stream:
                subprocess.run(cmd, stdout=stream, check=True, timeout=240)
            return
        except (subprocess.SubprocessError, OSError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def check_run(row):
    run = api("runs/" + row["run"])
    if (run["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"] or
            run["head_branch"] != "main" or run["head_sha"] != row["commit"] or
            run["path"] != ".github/workflows/" + row["workflow"] + ".yml" or
            run["event"] not in ("workflow_dispatch", "push") or run["status"] != "completed"):
        raise ValueError("Unexpected source for " + row["name"])
    # Earlier Windows jobs emitted 19 usable archives. Only the locked
    # replacement may supply shard 15. All other runs must have succeeded.
    if run["conclusion"] != "success" and row["run"] not in ("52573923329", "52578536184"):
        raise ValueError("Unsuccessful build " + row["run"])


def verify(path, row):
    if path.is_symlink() or not path.is_file() or digest(path) != row["sha256"]:
        raise ValueError("Missing or incorrect ZIP for " + row["name"])


def verify_all(target, folder=CACHE):
    rows = read_lock(target)
    if {p.name for p in folder.iterdir()} != {n + ".zip" for n in rows}:
        raise ValueError("Unexpected files in " + str(folder))
    for name, row in rows.items():
        verify(folder / (name + ".zip"), row)
    print(f"Verified {len(rows)} original ZIPs for {key(target)}", flush=True)


def fetch(target):
    rows = read_lock(target)
    CACHE.mkdir()
    runs = {r["run"]: r for r in rows.values()}
    for row in rows.values():
        if any(row[k] != runs[row["run"]][k] for k in ("commit", "workflow")):
            raise ValueError("Inconsistent run metadata")
    def download(row):
        path = CACHE / (row["name"] + ".zip")
        api("artifacts/" + row["artifact"] + "/zip", path)
        verify(path, row)
        print(row["name"], row["run"], path.stat().st_size, flush=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(check_run, runs.values()))
        list(pool.map(download, rows.values()))
    verify_all(target)


def unpack(target, folder=CACHE):
    verify_all(target, folder)
    for name in read_lock(target):
        if name.startswith("net-"):
            base = Path("net")
        elif target == "windows":
            base = Path("fetched") / name
        elif name == "elf-fonts":
            base = Path("fonts")
        else:
            base = Path(".")
        with ZipFile(folder / (name + ".zip")) as archive:
            archive.extractall(base)
    print("Restored source-built inputs for", target, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("key", "fetch", "verify", "unpack"))
    parser.add_argument("target", choices=TARGETS)
    args = parser.parse_args()
    if args.action == "key":
        print(key(args.target))
    else:
        {"fetch": fetch, "verify": verify_all, "unpack": unpack}[args.action](args.target)
