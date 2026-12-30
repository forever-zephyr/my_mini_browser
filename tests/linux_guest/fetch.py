"""Use the reviewed CLI, including its original UPX wrapper, in every VM."""
from hashlib import sha256
from pathlib import Path
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ci"))
from notices import artifacts, builds, read_member

run, revision, name, member = builds["linux"]
item = artifacts(run)[name]
assert member == "mmb" and item["workflow"] == ".github/workflows/relink.yml"
assert item["commit"] == revision and item["conclusion"] == "success"
data = read_member(item, member, standalone=True)
digest = sha256(data).hexdigest()
rows = Path("README.md").read_text().split("## 0.1.0-dev 开发包", 1)[1].split("### 早期开发包", 1)[0].splitlines()
link = f"/actions/runs/{run}/artifacts/{item['artifact']}"
row, = [line for line in rows if link in line]
assert item["digest"].removeprefix("sha256:") in row and revision[:7] in row
assert rows.count(f"| `mmb` | {len(data):,} | `{digest}` |") == 1
print("Reviewed Linux CLI", run, revision, len(data), digest, flush=True)
(Path(os.environ["RUNNER_TEMP"]) / "mmb").write_bytes(data)
