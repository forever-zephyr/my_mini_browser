"""Serve a disposable DAV filesystem outside the VM, on the isolated TAP link."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import json
import os
import shutil
import socket
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apache_dav import apache


work, suite, binary = sys.argv[1:]
assert os.getuid() != 0 and {n for _, n in socket.if_nameindex()} == {"lo", "mmbtap"}
assert not run(["ip", "route", "show", "default"], capture_output=True, check=True).stdout
with TemporaryDirectory(dir=work) as tmp:
    root = Path(tmp)
    app = root / "mmb"
    shutil.copyfile(binary, app)
    app.chmod(0o700)
    with apache(root, address="192.0.2.1") as (env, remote, port):
        profile = root / "peer.mmb"

        def cli(*args, conflict=False):
            result = run([app, "--config", profile, *args], env=env, cwd=root,
                         capture_output=True, text=True, timeout=40)
            assert result.returncode == (2 if conflict else 0), result
            if conflict:
                assert "WebDAV conflict" in result.stderr, result
            return result.stdout

        cli("--bookmark", "https://reader.mmb.test/first", "--push")
        initial = profile.read_bytes()
        assert initial == remote.read_bytes()
        # The second disk carries only this instance's temporary account,
        # URL and public CA. Never pass runner credentials or the private key.
        media = root / "media"
        media.mkdir()
        shutil.copyfile(root / "root.pem", media / "dav.crt")
        (media / "dav.json").write_text(json.dumps({k: env[k] for k in
            ("MMB_DAV_URL", "MMB_DAV_USER", "MMB_DAV_PASSWORD")}))
        disk = root / "peer.img"
        with disk.open("wb") as output:
            output.truncate(16 * 1024 * 1024)
        run(["mkfs.ext4", "-q", "-F", "-d", media, disk], check=True)
        run(["bash", "tests/linux_distribution/launch.sh", work, suite, "sync", disk], check=True)
        changed = remote.read_bytes()
        assert changed != initial
        cli("--push", conflict=True)
        assert remote.read_bytes() == changed and profile.read_bytes() == initial
        assert cli("--pull", "--list") == "https://reader.mmb.test/first\nhttps://reader.mmb.test/第二页\n"
        assert profile.read_bytes() == changed and b"zoom=135\n" in changed
        rows = (root / "clients.log").read_text().splitlines()
        for item in ("192.0.2.1 PUT /settings.mmb 201", "192.0.2.2 GET /settings.mmb 200",
                     "192.0.2.2 PUT /settings.mmb 204", "192.0.2.1 PUT /settings.mmb 412",
                     "192.0.2.1 GET /settings.mmb 200"):
            assert item in rows, (item, rows)
        print("WebDAV clients on separate systems", rows)
        print("Verified guest update, peer conflict, unchanged files on rejection and exact refresh")
