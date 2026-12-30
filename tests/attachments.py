"""Receive a real attachment and compare its contents, including NULs."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Thread
import sys

payload = bytes(range(256)) * 512
limit = 16 * 1024 * 1024


class Files(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.received.append(self.path)
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/file")
            self.end_headers()
            return
        if self.path == "/document":
            self.send_response(200)
            self.send_header("Content-Type","text/html")
            self.end_headers()
            self.wfile.write(b"<!doctype html><title>Document</title>")
            return
        self.send_response(503 if self.path == "/unavailable" else 200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", 'attachment; filename="from-server.bin"')
        if self.path != "/stream-over":
            length = {"/at-limit": limit, "/over": limit + 1,
                      "/truncated": len(payload) + 1}.get(self.path, len(payload))
            self.send_header("Content-Length", str(length))
        self.end_headers()
        if self.path in ("/at-limit", "/stream-over", "/over"):
            try:
                for _ in range(limit // len(payload)):
                    self.wfile.write(payload)
                if self.path != "/at-limit":
                    self.wfile.write(b"!")
            except (BrokenPipeError, ConnectionResetError):
                if self.path == "/at-limit":
                    raise
            return
        for start in range(0, len(payload), 4096):
            self.wfile.write(payload[start:start+4096])


app = Path(sys.argv[1]).resolve()
with ThreadingHTTPServer(("127.0.0.1", 0), Files) as server, TemporaryDirectory() as temp:
    server.received = []
    Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        if app.name == "mmb":
            dest = Path(temp)/"user-chosen.bin"
            def fetch(path, output=dest):
                return run([app, "--timeout", "12", "--download", output, base+path],
                           cwd=temp, capture_output=True, timeout=25)
            result = fetch("/redirect")
            assert result.returncode == 0 and not result.stdout and dest.read_bytes()==payload, result
            assert server.received == ["/redirect", "/file"], server.received
            restricted = Path(temp)/"tcp-only.bin"
            result = run([app, "--tcp-only", "--allow-tcp-port", str(server.server_port),
                          "--timeout", "12", "--download", restricted, base+"/redirect"],
                         cwd=temp, capture_output=True, timeout=25)
            assert result.returncode == 0 and not result.stdout and restricted.read_bytes() == payload, result
            assert server.received == ["/redirect", "/file"] * 2
            print("TCP-only redirect and attachment verified", len(payload), "bytes", flush=True)
            target = Path(temp)/"address.bin"
            for address in ("127.0.0.2", "127.0.0.1"):
                result = run([app, "--allow-ip", address, "--download", target, base+"/file"],
                             cwd=temp, capture_output=True, timeout=25)
                if address == "127.0.0.2":
                    assert result.returncode == 2 and b"--allow-ip rejected" in result.stderr, result
                    assert not target.exists() and len(server.received) == 4
                else:
                    assert result.returncode == 0 and not result.stdout and target.read_bytes() == payload, result
            print("IP-restricted attachment refused without a file, then verified", len(payload), "bytes", flush=True)
            dest.write_bytes(b"preserve")
            assert fetch("/file").returncode != 0 and dest.read_bytes()==b"preserve"
            assert fetch("/document", "other.bin").returncode != 0
            assert not (Path(temp)/"other.bin").exists()
            result = fetch("/at-limit", "limit.bin")
            assert result.returncode == 0, result
            assert (Path(temp)/"limit.bin").read_bytes() == payload * (limit // len(payload))
            for path in ("/over", "/stream-over", "/truncated", "/unavailable"):
                result = fetch(path, "rejected.bin")
                assert result.returncode == 2 and not result.stdout, result
                assert b"timed out" not in result.stderr.lower(), result
                assert not (Path(temp)/"rejected.bin").exists(), path
                assert not list(Path(temp).glob("rejected.bin.tmp.*")), path
                print("Rejected without partial file", path, result.stderr[-160:].decode(errors="replace"),
                      flush=True)
            print("Exact 16 MiB, oversized known/unknown lengths, short body and HTTP error verified", flush=True)
        else:
            result = run([app, base+"/redirect"], cwd=temp, stdout=-1, timeout=30)
            print(result.stdout, flush=True)
            assert result.returncode == 0 and b"131072 bytes, verified=1" in result.stdout, result
            assert server.received == ["/redirect", "/file"], server.received
        assert not (Path(temp)/"from-server.bin").exists()
        print("Redirect and binary attachment bytes verified", flush=True)
    finally:
        server.shutdown()
