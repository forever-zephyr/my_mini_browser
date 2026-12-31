"""Run with the guest's Python, unprivileged home directory and system CA store."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Thread
import os
import platform
import re
import socket
import ssl
import sys

stage, = sys.argv[1:]
assert stage in ("untrusted", "write", "read")
assert os.getuid() == 1000 and os.getgid() != 0 and 0 not in os.getgroups()
assert [name for _, name in socket.if_nameindex()] == ["lo"]
assert not any(k.startswith(("MMB_", "SSL_CERT_", "XDG_")) for k in os.environ)
assert "lsm=" not in Path("/proc/cmdline").read_text()
home = Path.home()
app = "/usr/local/bin/mmb"
url = "https://reader.mmb.test:18443/draft"
visits = []
hellos = []


class Draft(BaseHTTPRequestHandler):
    def do_GET(self):
        visits.append((self.headers["Host"], self.path, self.headers.get("Cookie")))
        html = """<!doctype html><meta charset=utf-8><title>pending</title><script>
          const storage = localStorage, text = "第七页 📖";
          if (sessionStorage.getItem('page') !== null) throw Error('unexpected session');
          if ('STAGE' === 'write') {
            if (storage.length || document.cookie) throw Error('unexpected old state');
            storage.setItem('draft', text);
            sessionStorage.setItem('page', '1');
            document.cookie = 'theme=dark; Path=/; Secure; Max-Age=3600; SameSite=Lax';
            document.cookie = 'temporary=yes; Path=/; Secure';
            if (!document.cookie.includes('temporary=yes')) throw Error('no session preference');
          } else if (document.cookie !== 'theme=dark') throw Error('wrong persisted preference');
          if (storage.getItem('draft') === text) document.title = 'STAGE-' + text;
        </script>""".replace("STAGE", stage).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)


def cli(*args, ok=True):
    result = run([app, *args], cwd=home, capture_output=True, text=True, timeout=30)
    assert result.returncode == (0 if ok else 2), result
    return result


def verify():
    args = ["-d", "--title", "--timeout", "12"]
    if stage == "untrusted":
        rejected = cli(*args, url, ok=False)
        assert not rejected.stdout and "Network error -207" in rejected.stderr and not visits, rejected
        assert hellos and set(hellos) == {"reader.mmb.test"}, hellos
        print("Guest system trust rejected untrusted TLS before any HTTP request")
        return
    profile = home / ".config/my-mini-browser/settings.mmb"
    if stage == "write":
        assert not profile.exists()
        cli("--home", url, "--bookmark", url, "--zoom", "125")
    assert profile.is_file() and profile.stat().st_uid == os.getuid()
    assert "zoom=125" in profile.read_text().splitlines()
    assert cli("--list").stdout == url + "\n"
    loaded = cli(*args, "--open-home")
    assert loaded.stdout == f"{stage}-第七页 📖\n", loaded
    expected = None if stage == "write" else "theme=dark"
    assert visits == [("reader.mmb.test:18443", "/draft", expected)], visits
    match = re.search(r"Page file restrictions enabled, Landlock ABI (\d+)", loaded.stderr)
    expected_abi = {"noble": "4", "trixie": "6"}[platform.freedesktop_os_release()["VERSION_CODENAME"]]
    assert match and match[1] == expected_abi, loaded
    print("Guest verified HTTPS", stage, "Landlock ABI", match[1], "bookmark, draft and cookie lifetime")
    if stage == "read":
        with TemporaryDirectory() as folder:
            run(["/opt/mmb/policy", expected_abi], cwd=folder, check=True, timeout=15)
        protected = cli(*args, "--require-landlock", "--tcp-only", "--allow-ip", "127.0.0.1",
                        "--allow-tcp-port", "18443", "--open-home")
        assert protected.stdout == loaded.stdout and visits == visits[:1] * 2, protected
        attempts = len(hellos)
        denied = cli(*args, "--allow-tcp-port", "18444", "--open-home", ok=False)
        assert "Network error" in denied.stderr and not denied.stdout and len(visits) == 2, denied
        assert len(hellos) == attempts
        print("Guest allowed the HTTPS origin and refused the unlisted port")


context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain("page.crt", "page.key")
context.set_servername_callback(lambda sock, name, ctx: hellos.append(name))
with ThreadingHTTPServer(("127.0.0.1", 18443), Draft) as server:
    server.socket = context.wrap_socket(server.socket, server_side=True)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        verify()
    finally:
        server.shutdown()

if stage == "read":
    for script in ("command", "documents", "attachments", "apache_dav"):
        run([sys.executable, "-u", f"/opt/mmb/{script}.py", app], cwd=home, timeout=95, check=True)
        print("Guest suite passed", script)
