"""Reviewed kernel receipts are independent of both Actions retention and OCI tags."""
import json
from pathlib import Path
import re

from kernel_inputs import TARGETS, key

LOCKS = Path(__file__).resolve().parents[1] / "inputs"


def read_pin(target):
    if target not in TARGETS:
        raise ValueError("Unknown kernel target")
    path = LOCKS / f"link-{target}.json"
    if not path.exists():
        return None
    row = json.loads(path.read_bytes())
    patterns = {
        "tag": f"link-{target}-[a-f0-9]{{64}}",
        "baseline": f"{target}-v1-[a-f0-9]{{64}}",
        "commit": "[a-f0-9]{40}",
        "run": "[1-9][0-9]*",
        "sha256": "[a-f0-9]{64}",
    }
    if (not isinstance(row, dict) or row.keys() != patterns.keys() or
            any(not isinstance(row[k], str) or not re.fullmatch(pattern, row[k])
                for k, pattern in patterns.items())):
        raise ValueError(f"Invalid kernel receipt in {path.name}")
    if row["baseline"] != key(target):
        return None
    return row


def pinned_receipt(target, tag):
    row = read_pin(target)
    return row if row and row["tag"] == tag else None


def kit_reference(tag, sha256):
    # Rebuilding the same inputs may produce a byte-distinct ZIP. Keep the
    # reviewed copy reachable. Verification still uses all 256 bits.
    return tag + "-" + sha256[:32]
