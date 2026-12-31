"""Preview Actions reuse and first-time OCI import without fetching kernel binaries."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine_cache import fingerprint, matching_receipts, toolchain
from kernel_inputs import api, key
from kernel_store import find_archive
from oci.receipts import read_pin
from oci.verified_kit import read_build_receipt, select_kit, verify_source


def retained_pair(target, row):
    """Check both artifacts on the same successful run, even after a later rebuild."""
    if not row:
        return None, None
    run, tag = row["run"], row["tag"]
    info = api("runs/" + run)
    verify_source(target, run, info)
    items = api(f"runs/{run}/artifacts?per_page=100")["artifacts"]
    live = [item for item in items if not item["expired"]]
    record = next((item for item in live if item["name"] == "receipt-" + tag), None)
    kit = select_kit(target, run, items) if any(item["name"] == tag for item in live) else None
    if record and read_build_receipt(target, run, info["head_sha"], tag, items) != row:
        raise ValueError("Build receipt disagrees with the selected record for " + run)
    return kit, record


def decision(pair, archive):
    if all(pair):
        return "Reuse the matching link kit and rebuild the application."
    if archive:
        return "Recompile the adapted units from the retained baseline."
    return "No matching kit or retained baseline. Check the original builds or the private backup."


def import_hint(target, tag, reviewed, pair, archive):
    """Suggest only a retained build for this exact checkout and toolchain."""
    if not archive:
        return "Restore the baseline archive before importing any link kit."
    if all(reviewed) and reviewed[0]["name"] == tag:
        run = reviewed[0]["workflow_run"]["id"]
        return f"Use `{target}_build=pinned` (reviewed run `{run}`)."
    if all(pair) and pair[0]["name"] == tag:
        run = pair[0]["workflow_run"]["id"]
        return f"Verify `{target}_build={run}` with publication off and review its receipt."
    return "Run `cache_mode=rebuild` and verify its new build ID before importing."


def describe(item):
    if not item:
        return "Unavailable"
    run = item["workflow_run"]["id"]
    url = f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{run}"
    return f"[{run}]({url}) · {item['expires_at']}"


def report(target):
    tag = fingerprint(target, toolchain(target))
    pin = read_pin(target)
    current, pair = None, (None, None)
    for row in matching_receipts(target, tag):
        candidate = retained_pair(target, row)
        # If every ZIP is missing, still show the first receipt's expiry.
        if current is None or all(candidate):
            current, pair = row, candidate
        if all(candidate):
            break
    reviewed = pair if pin == current else retained_pair(target, pin)
    archive = find_archive(target)
    matches = pin and pin["tag"] == tag
    ready = "present" if all(reviewed) and archive else "incomplete"
    token = "configured" if os.getenv("HUB_CONFIGURED") == "true" else "missing"
    publish = "on" if os.getenv("PUBLISH_ENABLED") == "true" else "off"
    if token == "missing":
        routing = "Skip Docker Hub and use the Actions-only path below."
        if publish == "on":
            routing += " A newly created kit would fail publication without a token."
    elif matches:
        routing = "Try the reviewed private link kit first. If unavailable, look up the current fingerprint."
    else:
        routing = "Look up the current fingerprint in Actions before trying any private link kit."
    return f"""### {target} · Kernel cache

**Default `auto` build** · {routing}

**Actions-only build** · {decision(pair, archive)}

The current fingerprint {"matches" if matches else "does not match"} the reviewed record for this baseline.

**First Docker Hub import for this checkout** · {import_hint(target, tag, reviewed, pair, archive)}

| Actions input | Build and expiration (UTC) |
| --- | --- |
| Current fingerprint · link kit | {describe(pair[0])} |
| Current fingerprint · receipt | {describe(pair[1])} |
| Reviewed build · link kit | {describe(reviewed[0])} |
| Reviewed build · receipt | {describe(reviewed[1])} |
| Baseline archive | {describe(archive)} |

- Inputs for first upload with `pinned` · {ready}
- Docker Hub token · {token}, automatic publication switch · {publish}
- Current fingerprint · `{tag}`
- Reviewed fingerprint · `{pin['tag'] if pin else 'none for this baseline'}`
- Baseline · `{key(target)}`

Only Actions metadata and small receipts were read. The build checks ZIP contents.
Use the separate private backup check to verify Docker Hub access and downloads.
"""


if __name__ == "__main__":
    summary = report(sys.argv[1])
    print(summary)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as output:
        output.write(summary)
