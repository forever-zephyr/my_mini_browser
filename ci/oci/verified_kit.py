"""Import an existing, tested link kit without having to run a new compiler job."""
import os
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine_cache import download, find_receipt
from kernel_inputs import TARGETS, api, digest
from kernel_store import transfer
from oci.receipts import kit_reference, read_pin


def select_kit(target, artifacts):
    if target not in TARGETS:
        raise ValueError("Unknown platform")
    kits = [item for item in artifacts if not item["expired"] and
            re.fullmatch(f"link-{target}-[a-f0-9]{{64}}", item["name"])]
    if len(kits) != 1:
        raise ValueError(f"Expected one retained {target} link kit from a cache-producing build")
    return kits[0]


def download_kit(target, run, folder):
    pinned = None
    if run == "pinned":
        pinned = read_pin(target)
        if not pinned:
            raise ValueError(f"No reviewed receipt for the current {target} baseline")
        run = pinned["run"]
    if not re.fullmatch("[1-9][0-9]*", run):
        raise ValueError("Expected a numeric Actions build ID or pinned")
    item = select_kit(target, api(f"runs/{run}/artifacts?per_page=100")["artifacts"])
    tag = item["name"]
    # Never use a checked-in record on its own to authorize publication.
    receipt = find_receipt(target, tag)
    if not receipt or receipt["run"] != run:
        raise ValueError("Select the latest successful build that produced this fingerprint")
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
