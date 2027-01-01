"""Cache link inputs only. Always rebuild the application and run its checks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from kernel_inputs import TARGETS, api, digest, key, unpack
from kernel_store import restore, transfer
from oci.receipts import kit_reference, pinned_receipt

KIT = Path("link-kit")
RECEIPT = Path("link-receipt.json")

# Only narrow the scope for reviewed files with platform-specific callers.
# An unlisted patch (including a newly added file) still affects every target.
SCOPED_INPUTS = {
    "bridge.py": {"windows"}, "kernel.py": {"windows"},
    "windows_keyboard.py": {"windows"}, "windows_menu.py": {"windows"},
    "windows_kernel_network.py": {"windows"}, "windows-pipe.cpp": {"windows"},
    "elf_revision.py": {"linux", "android"}, "elf_system.py": {"linux", "android"},
    "elf-page.cpp": {"linux", "android"},
    "android_page_trust.py": {"android"}, "android_shared_memory.py": {"android"},
    "android_teardown.py": {"android"},
    "android-heap.inc": {"android"}, "android-editing.inc": {"android"},
    "android-scroll.inc": {"android"}, "key_modifiers.py": {"windows", "android"},
    "auxiliary_links.py": {"windows", "android"}, "tab-link.inc": {"windows", "android"},
    "document_stop.py": {"windows", "android"},
}


def fingerprint(target, tools):
    # Include new patch modules by default. Host sources are compiled on every hit.
    transport = {"install-oci.sh", "kernel_store.py", "notices.py"}
    paths = sorted(p for p in Path("ci").iterdir() if p.is_file() and p.name not in transport
                   and target in SCOPED_INPUTS.get(p.name, TARGETS))
    paths += sorted(Path("core").glob("*.hpp")) + sorted(Path("core").glob("*.inc"))
    workflows = ["kernel", "snapshot"] if target == "windows" else ["ports", "relink", "elf-v8"]
    if target == "windows":
        paths.append(Path("windows/v8-memory.cpp"))
    paths += [Path(".github/workflows") / (name + ".yml") for name in workflows]
    inputs = {p.as_posix(): digest(p) for p in paths}
    identity = dict(target=target, baseline=key(target), tools=tools, files=inputs)
    value = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    return "link-" + target + "-" + value


def toolchain(target):
    tools = {"runner": os.getenv("ImageOS", os.name)}
    if target == "windows":
        compiler = "clang-cl"
        for item in ("VCToolsVersion", "WindowsSDKVersion"):
            tools[item] = os.environ[item]
    elif target == "android":
        ndk = Path(os.environ["ANDROID_NDK_HOME"])
        compiler = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android26-clang"
        tools["ndk"] = digest(ndk / "source.properties")
    else:
        compiler = "clang"
        tools["libc"] = subprocess.check_output(["ldd", "--version"], text=True).splitlines()[0]
    tools["cc"] = subprocess.check_output([compiler, "--version"], text=True)
    return tools


def files(target):
    # Collect before linking. Never archive a profile, a signing key or a linked application.
    paths = [Path("net")]
    if target == "windows":
        combined = Path("combined")
        paths += [combined / f"boundary-{i}.obj" for i in range(23)]
        paths += [combined / f"part{i}.lib" for i in range(12)]
        paths += [combined / f"kernel{i}.{suffix}" for i in range(20) for suffix in ("lib", "txt", "network")]
        paths += list(combined.glob("kernel*.defaults"))
        paths += [combined / item for item in ("pipe-check.obj", "v8-memory.obj", "setup-isolate-deserialize.obj",
                  "snapshot-external.obj", "YY_Thunks_x64.obj", "embedded.S", "snapshot_blob.bin",
                  "icudtl.dat", "mb.h", "curl")]
    else:
        paths += [Path(f"kernel{i}.a") for i in range(21)]
        paths += [Path(f"errors{i}.json") for i in range(20)]
        paths += [Path(name) for name in ("page.o", "compiled/part20.txt", "compiled/errors20.json",
                                         "libminiv8.a", "members.tsv", "runtime.sha256", "fonts")]
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(path)
        for member in sorted(path.rglob("*")) if path.is_dir() else [path]:
            if member.is_file():
                if member.is_symlink() or member.suffix.lower() in (".key", ".p12", ".jks", ".apk", ".pem"):
                    raise ValueError("Unexpected cache member " + str(member))
                yield member


def pack(target, tag):
    KIT.mkdir()
    path = KIT / "kernel.zip"
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=3, strict_timestamps=False) as z:
        for member in files(target):
            z.write(member, member.as_posix())
    # Link from the newly unpacked kit even on misses. Files present only in
    # the build tree must never hide an incomplete kit from the first run.
    with tempfile.TemporaryDirectory(dir=".") as old:
        folders = ("net", "combined") if target == "windows" else ("net", "fonts", "compiled")
        for folder in folders:
            shutil.move(folder, old)
        if target != "windows":
            for pattern in ("kernel*.a", "errors*.json", "page.o", "libminiv8.a", "members.tsv", "runtime.sha256"):
                for member in Path(".").glob(pattern):
                    shutil.move(str(member), old)
        with ZipFile(path) as archive:
            archive.extractall()
        list(files(target))
    receipt = dict(tag=tag, run=os.environ["GITHUB_RUN_ID"], commit=os.environ["GITHUB_SHA"],
                   sha256=digest(path), baseline=key(target))
    RECEIPT.write_text(json.dumps(receipt, sort_keys=True) + "\n")
    print("Packed link inputs", receipt, path.stat().st_size, flush=True)


def download(item, member):
    with tempfile.TemporaryDirectory() as tmp:
        outer = Path(tmp) / "download.zip"
        api(f"artifacts/{item['id']}/zip", outer)
        if "sha256:" + digest(outer) != item["digest"]:
            raise ValueError("Actions ZIP digest mismatch")
        with ZipFile(outer) as z:
            if z.namelist() != [member.name]:
                raise ValueError("Unexpected Actions ZIP members")
            z.extractall(member.parent)


def matching_receipts(target, tag):
    """Offer the first valid receipt for OCI, then runs still holding a ZIP."""
    workflow = "kernel" if target == "windows" else "relink"
    name = "receipt-" + tag
    items = api("artifacts?name=" + name + "&per_page=100")["artifacts"]
    retained = None
    for index, item in enumerate(items):
        if item["name"] != name or item["expired"]:
            continue
        run_id = item["workflow_run"]["id"]
        if retained is not None and run_id not in retained:
            continue
        run = api("runs/" + str(run_id))
        if (run["path"] != f".github/workflows/{workflow}.yml" or run["event"] != "workflow_dispatch" or
                run["head_branch"] != "main" or run["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"]
                or run["id"] != run_id or run["status"] != "completed" or run["conclusion"] != "success"):
            continue
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / RECEIPT.name
            download(item, path)
            row = json.loads(path.read_bytes())
        if (row["tag"] != tag or row["baseline"] != key(target) or row["commit"] != run["head_sha"]
                or row["run"] != str(run["id"]) or not re.fullmatch("[a-f0-9]{64}", row["sha256"])):
            raise ValueError("Inconsistent link input receipt")
        yield row
        # Reached only when the caller could not use this run. Receipts last
        # much longer than kits. Avoid fetching every obsolete run and ZIP.
        if retained is None and index + 1 < len(items):
            kits = api("artifacts?name=" + tag + "&per_page=100")["artifacts"]
            retained = {kit["workflow_run"]["id"] for kit in kits if kit["name"] == tag and not kit["expired"]}


def pull_kit(receipt, directory, source):
    try:
        transfer(kit_reference(receipt["tag"], receipt["sha256"]), directory,
                 {"kernel.zip": "sha256:" + receipt["sha256"]})
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        if source == "hub":
            raise
        print("::warning::Cannot use OCI link inputs, trying Actions", type(exc).__name__)
        shutil.rmtree(directory, ignore_errors=True)
        return False
    return True


def load_kit(target, tag, source):
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp) / "kit"
        path = directory / "kernel.zip"
        use_hub = source != "archive" and os.getenv("DOCKERHUB_TOKEN")
        # A reviewed receipt stays valid after the Actions artifacts expire.
        # Always authenticate the ZIP independently of the registry itself.
        pinned = pinned_receipt(target, tag) if use_hub else None
        if pinned and pull_kit(pinned, directory, source):
            print("Using repository-pinned receipt", pinned["run"], flush=True)
            receipt = pinned
        else:
            for receipt in matching_receipts(target, tag):
                if use_hub and (not pinned or pinned["sha256"] != receipt["sha256"]):
                    if pull_kit(receipt, directory, source):
                        break
                if source == "hub":
                    raise FileNotFoundError("No private OCI link inputs")
                # Once on the Actions fallback, do not retry an unavailable
                # registry for every historical build of the same inputs.
                use_hub = False
                items = api("runs/" + receipt["run"] + "/artifacts?per_page=100")["artifacts"]
                candidates = [v for v in items if v["name"] == tag and not v["expired"]]
                if not candidates:
                    print("No retained link ZIP for build", receipt["run"], flush=True)
                    continue
                if len(candidates) != 1 or str(candidates[0]["workflow_run"]["id"]) != receipt["run"]:
                    raise ValueError("Inconsistent link input artifacts")
                download(candidates[0], path)
                break
            else:
                return False
        if digest(path) != receipt["sha256"]:
            raise ValueError("Link inputs failed the independent receipt check")
        # The whole ZIP is authenticated before extraction.
        with ZipFile(path) as z:
            z.extractall()
        list(files(target))
    print("Reused verified link inputs", tag, "from", receipt["run"], flush=True)
    return True


def prepare(target, mode):
    tools = toolchain(target)
    tag = fingerprint(target, tools)
    print("Build fingerprint", tag, tools, flush=True)
    hit = False
    source = "auto" if mode == "rebuild" else mode
    if mode != "rebuild":
        hit = load_kit(target, tag, source)
    if not hit:
        print("Compiling current kernel changes using", key(target), flush=True)
        restore(target, source)
        unpack(target)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print("tag=" + tag, "hit=" + str(hit).lower(), sep="\n", file=output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "pack", "publish"))
    parser.add_argument("target", choices=TARGETS)
    parser.add_argument("--mode", choices=("auto", "rebuild", "archive", "hub"), default="auto")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.target, args.mode)
    elif args.action == "pack":
        pack(args.target, os.environ["ENGINE_TAG"])
    else:
        row = json.loads(RECEIPT.read_bytes())
        if row["run"] != os.environ["GITHUB_RUN_ID"] or row["tag"] != os.environ["ENGINE_TAG"]:
            raise ValueError("Wrong run or tag for publication")
        transfer(kit_reference(row["tag"], row["sha256"]), KIT,
                 {"kernel.zip": "sha256:" + row["sha256"]}, publish=True)
