"""Check system and explicit CA trust with two independent guest invocations."""
from pathlib import Path
from subprocess import run
import json
import os
import sys

assert os.getuid() == 1000
phase, = sys.argv[1:]
profile = Path.home() / "sync.mmb"
settings = json.loads(Path("/mnt/dav.json").read_text())
assert set(settings) == {"MMB_DAV_URL", "MMB_DAV_USER", "MMB_DAV_PASSWORD"}
assert settings["MMB_DAV_URL"].startswith("https://192.0.2.1:")


def sync(*args, ca=False, rejected=False):
    env = dict(os.environ, **settings)
    assert "MMB_CA_FILE" not in env
    if ca:
        env["MMB_CA_FILE"] = "/mnt/dav.crt"
    result = run(["/usr/local/bin/mmb", "--config", profile, *args], env=env,
                 cwd=Path.home(), text=True, capture_output=True, timeout=40)
    assert result.returncode == (2 if rejected else 0), result
    if rejected:
        assert "TLS certificate verification failed" in result.stderr and not result.stdout, result
    return result.stdout


if phase == "private":
    assert not profile.exists()
    sync("--pull", rejected=True)
    assert not profile.exists() and not profile.with_suffix(".mmb.dav").exists()
    assert sync("--pull", "--list", ca=True) == "https://reader.mmb.test/first\n"
    previous = profile.read_bytes()
    sync("--pull", rejected=True)
    assert profile.read_bytes() == previous
    print("Guest refused the untrusted DAV service before and after an explicit CA pull")
else:
    assert phase == "system"
    sync("--bookmark", "https://reader.mmb.test/第二页", "--zoom", "135", "--push")
    changed = profile.read_bytes()
    assert sync("--pull", "--list") == "https://reader.mmb.test/first\nhttps://reader.mmb.test/第二页\n"
    assert profile.read_bytes() == changed
    print("Guest used the installed system CA to update and retrieve the remote settings")
