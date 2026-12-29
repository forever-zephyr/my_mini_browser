"""Validate the actual evidence collected by the notices workflow."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import csv
import json

root = Path("review")
evidence = json.loads((root/"provenance.json").read_text())
assert set(evidence["packages"]) == {"windows", "linux", "android"}
counts = Counter()
for row in evidence["inventories"]:
    path = root/row["path"]
    assert path.is_file() and path.stat().st_size and sha256(path.read_bytes()).hexdigest() == row["sha256"]
    counts[row["target"], row["group"]] += 1
    if path.name == "kernel15.txt":
        assert row["run"] == 52578536184
for target in evidence["packages"]:
    assert counts[target, "kernel"] == 20
    assert counts[target, "v8"] == (12 if target == "windows" else 1)
    assert counts[target, "recompiled"] == (0 if target == "windows" else 1)
texts = json.loads((root/"notices.json").read_text())
seen = set()
for item in texts:
    file = root/"texts"/item["repository"]/item["path"]
    assert file.is_file() and file not in seen
    assert sha256(file.read_bytes()).hexdigest() == item["sha256"]
    assert item["revision"] in item["url"]
    seen.add(file)
assert len({t["repository"] for t in texts}) == 9
for name in ("LICENSE", "third_party/blink/LICENSE_FOR_ABOUT_CREDITS", "third_party/icu/LICENSE",
             "third_party/skia/LICENSE", "third_party/libuv/include/uv/version.h", "v8/include/v8-version.h"):
    assert root/"texts/weolar/miniblink132"/name in seen, name
with (root/"components.tsv").open() as f:
    rows = {row["component"]: row for row in csv.DictReader(f, delimiter="\t")}
for name in ("third_party/blink", "third_party/skia", "v8"):
    assert all(int(rows[name][target]) > 0 for target in evidence["packages"]), name
for path in root.rglob("*"):
    if path.is_file():
        assert path in seen or path.suffix in (".json", ".tsv", ".txt", ".md"), path
print("Reviewed inventory and notice digests", len(evidence["inventories"]), len(seen))
print("Subtrees to review", [key for key, row in rows.items() if row["standalone_notice_in_subtree"] == "review"])
