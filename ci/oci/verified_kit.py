"""Import an existing, tested link kit without having to run a new compiler job."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine_cache import RECEIPT, download
from kernel_inputs import TARGETS, api, digest, key
from kernel_store import transfer
from oci.receipts import kit_reference, read_pin


def verify_artifact_run(item, run):
    origin = item.get("workflow_run")
    if not isinstance(origin, dict) or str(origin.get("id")) != run:
        raise ValueError(f"Artifact {item['name']} does not belong to build {run}")


def select_kit(target, run, artifacts):
    if target not in TARGETS:
        raise ValueError("Unknown platform")
    kits = [item for item in artifacts if not item["expired"] and
            re.fullmatch(f"link-{target}-[a-f0-9]{{64}}", item["name"])]
    if len(kits) != 1:
        raise ValueError(f"Expected one retained {target} link kit from a cache-producing build")
    verify_artifact_run(kits[0], run)
    return kits[0]


def verify_source(target, run, info):
    workflow = "kernel" if target == "windows" else "relink"
    if (target not in TARGETS or str(info["id"]) != run or
            info["path"] != f".github/workflows/{workflow}.yml" or
            info["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"] or
            info["head_branch"] != "main" or info["event"] != "workflow_dispatch" or
            info["status"] != "completed" or info["conclusion"] != "success" or
            not re.fullmatch("[0-9a-f]{40}", info["head_sha"])):
        raise ValueError("Expected a successful manual build on main for " + target)


def read_build_receipt(target, run, commit, tag, artifacts):
    # Rebuilding identical inputs can produce a different ZIP. Look up both
    # artifacts on the selected run, without consulting the newest tag match.
    matches = [a for a in artifacts if not a["expired"] and a["name"] == "receipt-" + tag]
    if len(matches) != 1:
        raise ValueError("Expected one retained receipt from build " + run)
    verify_artifact_run(matches[0], run)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / RECEIPT.name
        download(matches[0], path)
        row = json.loads(path.read_bytes())
    if (not isinstance(row, dict) or not isinstance(row.get("sha256"), str) or
            not re.fullmatch("[a-f0-9]{64}", row["sha256"]) or
            row != dict(tag=tag, run=run, commit=commit, baseline=key(target), sha256=row["sha256"])):
        raise ValueError("Receipt does not match selected build " + run)
    return row


def download_kit(target, run, folder):
    pinned = None
    if run == "pinned":
        pinned = read_pin(target)
        if not pinned:
            raise ValueError(f"No reviewed receipt for the current {target} baseline")
        run = pinned["run"]
    if not re.fullmatch("[1-9][0-9]*", run):
        raise ValueError("Expected a numeric Actions build ID or pinned")
    info = api("runs/" + run)
    verify_source(target, run, info)
    artifacts = api(f"runs/{run}/artifacts?per_page=100")["artifacts"]
    item = select_kit(target, run, artifacts)
    tag = item["name"]
    # Never use a checked-in record on its own to authorize publication.
    receipt = read_build_receipt(target, run, info["head_sha"], tag, artifacts)
    if pinned is not None and pinned != receipt:
        raise ValueError("Repository receipt does not match the successful build")
    folder.mkdir()
    path = folder / "kernel.zip"
    download(item, path)
    if digest(path) != receipt["sha256"]:
        raise ValueError("Kit does not match the independent build receipt")
    print("Verified prior link inputs", tag, "from", run, path.stat().st_size, flush=True)
    return receipt


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "kit"
        token = os.environ.pop("DOCKERHUB_TOKEN")
        row = download_kit(os.environ["TARGET"], os.environ["KIT_RUN"], folder)
        os.environ.pop("GH_TOKEN", None)
        os.environ["DOCKERHUB_TOKEN"] = token
        transfer(kit_reference(row["tag"], row["sha256"]), folder,
                 {"kernel.zip": "sha256:" + row["sha256"]}, publish=True)
