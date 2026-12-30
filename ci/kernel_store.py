"""Verified transport for the locked inputs. The registry never defines trust."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request
from zipfile import ZipFile

from kernel_inputs import CACHE, TARGETS, api, digest, fetch, key, read_lock, unpack, verify_all

HUB = "docker.io/foreverzephyr/my-mini-browser-kernel"
LOCAL = "127.0.0.1:5083/ci/kernel"
MEDIA = "application/vnd.mmb.kernel.inputs.v1"


def find_archive(target):
    name = "kernel-inputs-" + key(target)
    results = api("artifacts?name=" + name + "&per_page=100")
    # IDs and API order can disagree with retention, especially after reruns.
    candidates = sorted(results["artifacts"], key=lambda a: datetime.fromisoformat(a["expires_at"]), reverse=True)
    for archive in candidates:
        if archive["name"] != name or archive["expired"]:
            continue
        run_id = archive["workflow_run"]["id"]
        run = api(f"runs/{run_id}")
        if (run["path"] != ".github/workflows/kernel-inputs.yml" or
                run["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"] or
                run["head_branch"] != "main" or run["event"] != "workflow_dispatch" or
                run["conclusion"] != "success"):
            continue
        return archive
    return None


def restore_archive(target):
    archive = find_archive(target)
    if not archive:
        raise FileNotFoundError("kernel-inputs-" + key(target))
    with tempfile.TemporaryDirectory() as tmp:
        outer = Path(tmp) / "archive.zip"
        api(f"artifacts/{archive['id']}/zip", outer)
        if "sha256:" + digest(outer) != archive["digest"]:
            raise ValueError("GitHub archive digest mismatch")
        with ZipFile(outer) as z:
            if sorted(z.namelist()) != sorted(n + ".zip" for n in read_lock(target)):
                raise ValueError("Unexpected archive inventory")
            z.extractall(CACHE)
    verify_all(target)
    print("Restored GitHub archive", archive["workflow_run"]["id"], archive["name"], flush=True)


def check_private(username, token):
    # Reject a missing repository instead of allowing auto-creation as public.
    if username != HUB.split("/")[1] or not token:
        raise ValueError("Configure Docker Hub credentials for the expected owner")
    base = "https://hub.docker.com/v2/"
    login = urllib.request.Request(base + "auth/token",
                                   json.dumps({"identifier": username, "secret": token}).encode(),
                                   {"Content-Type": "application/json"})
    with urllib.request.urlopen(login, timeout=25) as response:
        bearer = json.load(response)["access_token"]
    _, owner, name = HUB.split("/")
    query = urllib.request.Request(base + f"namespaces/{owner}/repositories/{name}",
                                   headers={"Authorization": "Bearer " + bearer})
    with urllib.request.urlopen(query, timeout=25) as response:
        repo = json.load(response)
    if repo.get("is_private") is not True or repo.get("namespace") != owner or repo.get("name") != name:
        raise ValueError("Docker Hub repository must already exist and be private")


def check_manifest(expected, document):
    if document.get("artifactType") != MEDIA or document.get("schemaVersion") != 2:
        raise ValueError("Unexpected artifact type")
    layers = document["layers"]
    actual = {item["annotations"]["org.opencontainers.image.title"]: item["digest"] for item in layers}
    if len(layers) != len(expected) or actual != expected:
        raise ValueError("OCI layers do not match the repository lock")


def registry(target, publish=False, local=False):
    expected = {name + ".zip": "sha256:" + row["sha256"] for name, row in read_lock(target).items()}
    transfer(key(target), CACHE, expected, publish, local)


def transfer(tag, folder, expected, publish=False, local=False):
    # The login process receives its password on stdin only. Other ORAS
    # operations use the short-lived registry config and need neither token.
    env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN", "DOCKERHUB_TOKEN")}
    def oras(*args, timeout=60, **kwargs):
        subprocess.run(["oras", *args], env=env, check=True, timeout=timeout, **kwargs)

    def validate(path):
        if {p.name for p in path.iterdir()} != set(expected):
            raise ValueError("Unexpected files in " + str(path))
        for name, value in expected.items():
            if (path / name).is_symlink() or "sha256:" + digest(path / name) != value:
                raise ValueError("Digest mismatch for " + name)
        print("Verified", len(expected), "OCI files for", tag, flush=True)
    repository = LOCAL if local else HUB
    ref = repository + ":" + tag
    with tempfile.TemporaryDirectory() as tmp:
        config = str(Path(tmp).resolve() / "config.json")
        options = ["--plain-http"] if local else ["--registry-config", config]
        if not local:
            if (os.environ.get("GITHUB_REF") != "refs/heads/main" or
                    os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"):
                raise ValueError("Docker Hub access requires a manual run on main")
            username = os.environ.get("DOCKERHUB_USERNAME") or "foreverzephyr"
            token = os.environ.get("DOCKERHUB_TOKEN")
            check_private(username, token)
            oras("login", "--registry-config", config, "-u", username,
                 "--password-stdin", repository.split("/", 1)[0], input=token.encode())
        if publish:
            validate(folder)
            files = [name + ":application/zip" for name in sorted(expected)]
            oras("push", *options, "--artifact-type", MEDIA, ref, *files, cwd=folder, timeout=600)
        raw = Path(tmp) / "manifest.json"
        oras("manifest", "fetch", *options, "-o", raw, ref)
        check_manifest(expected, json.loads(raw.read_bytes()))
        pinned = repository + "@sha256:" + digest(raw)
        print("Verified registry manifest", pinned, flush=True)
        destination = Path(tmp) / "readback" if publish else folder
        oras("pull", *options, "-o", destination, pinned, timeout=600)
        validate(destination)


def restore(target, source):
    if source == "original":
        return fetch(target)
    if source in ("auto", "hub") and (source == "hub" or os.environ.get("DOCKERHUB_TOKEN")):
        try:
            return registry(target)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            if source == "hub":
                raise
            print("::warning::Docker Hub restore failed, trying pinned GitHub inputs", type(error).__name__)
            shutil.rmtree(CACHE, ignore_errors=True)
    try:
        restore_archive(target)
    except (FileNotFoundError, subprocess.SubprocessError):
        if source != "auto":
            raise
        print("No retained archive available, trying original source runs", flush=True)
        fetch(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("restore", "publish"))
    parser.add_argument("target", choices=TARGETS)
    parser.add_argument("--source", choices=("auto", "archive", "hub", "original"), default="auto")
    parser.add_argument("--unpack", action="store_true")
    args = parser.parse_args()
    if CACHE.exists():
        raise FileExistsError(CACHE)
    token = os.environ.pop("DOCKERHUB_TOKEN", "")
    if args.action == "publish":
        restore(args.target, "archive")
        os.environ["DOCKERHUB_TOKEN"] = token
        registry(args.target, publish=True)
    else:
        if token:
            os.environ["DOCKERHUB_TOKEN"] = token
        restore(args.target, args.source)
        if args.unpack:
            unpack(args.target)
