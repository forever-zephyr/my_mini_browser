"""Prepare reviewed Android builds for an upgrade test or an opt-in development signature."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from notices import api, artifacts, read_member

# Bind signing to the exact verified APK, including the original signature.
# Each new version requires review in Git. Never sign a caller-supplied file or URL.
BUILDS = {
    "legacy": (1, 52762328390, "240c1e270a7d95f1e35bdad3359d45e6cd3693a4",
               "008cbf9533a244e64f95d1c67c66041694c2a6a89852ec8a8284e0996f5ad724"),
    "previous": (22, 52960935673, "f8ea0e9f44d386cbd3d80790131ba24155f70116",
                 "6678406b8ac583549e151abe4487898a43185e3ddb1a005337226d3d02183221"),
    "after": (23, 52974083279, "da7bcd95e259cceba64304137d1d4f117fad6cbc",
              "681f741e5b93ca927eedfbbfd91e419fb39b014fad0013fe79a1af823be587f7"),
}
PACKAGE = "org.minibrowser.mmb.dev"
MEMBERS = {"AndroidManifest.xml", "classes.dex", "lib/arm64-v8a/libmmb.so"}


def selected_build(which):
    if which == "after":
        return BUILDS["after"]
    source = os.environ.get("UPGRADE_FROM", "previous")
    if which != "before" or source not in ("previous", "legacy"):
        raise ValueError("Choose an approved upgrade source")
    return BUILDS[source]


def fetch(which, work):
    _, run, revision, expected = selected_build(which)
    info = json.loads(api(f"actions/runs/{run}"))
    item = artifacts(run)["android-arm64-development"]
    if (info["event"] != "workflow_dispatch" or item["workflow"] != ".github/workflows/relink.yml"
            or item["commit"] != revision or item["conclusion"] != "success"):
        raise ValueError("Expected an approved Android build on main")
    data = read_member(item, "MiniBrowser-dev.apk", standalone=True)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Unexpected development APK digest")
    (work / f"{which}.original.apk").write_bytes(data)
    print("Verified upgrade source", which, run, revision, expected, flush=True)


def inspect_apk(path, code):
    tools = Path(os.environ["ANDROID_HOME"]) / "build-tools/35.0.0"
    output = subprocess.check_output([tools/"apksigner", "verify", "--print-certs", path], text=True)
    certificates = re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([0-9a-f]{64})$", output, re.M)
    if len(certificates) != 1:
        raise ValueError("Expected a single signing certificate")
    subprocess.run([tools/"zipalign", "-c", "-P", "16", "4", path], check=True)
    badging = subprocess.check_output([tools/"aapt", "dump", "badging", path], text=True)
    if not badging.startswith(f"package: name='{PACKAGE}' versionCode='{code}' "):
        raise ValueError("Unexpected application ID or version code")
    with ZipFile(path) as apk:
        names = [name for name in apk.namelist() if not name.startswith("META-INF/")]
        if len(names) != len(set(names)) or not MEMBERS <= set(names) <= MEMBERS | {"resources.arsc"}:
            raise ValueError("Review changed APK contents")
        parts = {name: hashlib.sha256(apk.read(name)).hexdigest() for name in names}
    print("Verified APK", path.name, "versionCode", code, "certificate SHA-256", certificates[0],
          "APK SHA-256", hashlib.sha256(path.read_bytes()).hexdigest(), flush=True)
    return certificates[0], parts


def sign(which, work, store, alias, passwords, result):
    original = work / f"{which}.original.apk"
    code, _, _, expected = selected_build(which)
    if hashlib.sha256(original.read_bytes()).hexdigest() != expected:
        raise ValueError("Refusing to sign an unreviewed APK")
    old_cert, contents = inspect_apk(original, code)
    signer = Path(os.environ["ANDROID_HOME"]) / "build-tools/35.0.0/apksigner"
    subprocess.run([signer, "sign", "--ks", store, "--ks-key-alias", alias,
                    "--ks-pass", "env:ANDROID_STORE_PASSWORD", "--key-pass", "env:ANDROID_KEY_PASSWORD",
                    "--out", result, original], env={**os.environ, **passwords}, check=True)
    new_cert, signed = inspect_apk(result, code)
    if old_cert == new_cert or contents != signed:
        raise ValueError("Signing must change only the APK signature")
    print("Unchanged manifest, DEX and ARM64 library", which, flush=True)
    return new_cert


def prepare(work, test):
    with TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as private:
        store = Path(private) / "app.jks"
        if test:
            alias = "upgrade-test"
            passwords = {name: secrets.token_hex(24) for name in ("ANDROID_STORE_PASSWORD", "ANDROID_KEY_PASSWORD")}
            temporary = Path(private) / "temporary.jks"
            subprocess.run(["keytool", "-genkeypair", "-keystore", temporary, "-storetype", "JKS",
                            "-storepass:env", "ANDROID_STORE_PASSWORD", "-keypass:env", "ANDROID_KEY_PASSWORD",
                            "-alias", alias, "-keyalg", "RSA", "-keysize", "2048", "-validity", "2",
                            "-dname", "CN=Disposable Mini Browser upgrade test"],
                           env={**os.environ, **passwords}, check=True)
            before = sign("before", work, temporary, alias, passwords, work/"before.apk")
            encoded = base64.b64encode(temporary.read_bytes())
            temporary.unlink()
        else:
            alias = os.environ.pop("ALIAS", "")
            passwords = {name: os.environ.pop(name, "") for name in ("ANDROID_STORE_PASSWORD", "ANDROID_KEY_PASSWORD")}
            encoded = os.environ.pop("KEY_JKS", "")
        if not alias or not encoded or not all(passwords.values()):
            raise ValueError("Missing Android signing configuration")
        store.write_bytes(base64.b64decode(encoded, validate=True))
        if test:
            after = sign("after", work, store, alias, passwords, work/"after.apk")
            if before != after or selected_build("before")[0] >= selected_build("after")[0]:
                raise ValueError("Upgrade requires one certificate and increasing version codes")
        else:
            sign("after", work, store, alias, passwords, work/"MiniBrowser-update.apk")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("fetch-pair", "prepare-test", "fetch-update", "sign-update"))
    action = parser.parse_args().action
    if (os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or os.environ.get("BUILD") != str(BUILDS["after"][1])):
        raise SystemExit("Choose the reviewed Android build on main: " + str(BUILDS["after"][1]))
    work = Path(os.environ["RUNNER_TEMP"]) / "mmb-upgrade"
    if action.startswith("fetch"):
        work.mkdir(mode=0o700)
        if action == "fetch-pair":
            fetch("before", work)
        fetch("after", work)
    else:
        prepare(work, action == "prepare-test")
