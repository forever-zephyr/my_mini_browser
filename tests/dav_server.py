"""Exercise the static client over a real TLS socket and on-disk resources."""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
from threading import Thread


class Resources(BaseHTTPRequestHandler):
    def reply(self, code, data=b"", etag=None, location=None):
        self.send_response(code)
        if etag:
            self.send_header("ETag", etag)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        expected = "Basic " + base64.b64encode(b"test:local-only").decode()
        if self.headers.get("Authorization") != expected:
            self.reply(401)
            return False
        return True

    def do_GET(self):
        if not self.authorized():
            return
        if self.path == "/redirect":
            return self.reply(302, location="/settings")
        if self.path == "/broken":
            return self.reply(200, b"MMB/1\nhome=invalid\nzoom=100\n")
        if self.path == "/large":
            return self.reply(200, b"x" * 262145)
        if self.path == "/weak":
            return self.reply(200, resource.read_bytes(), 'W/"weak"')
        if self.path == "/changing":
            self.server.reads += 1
            if self.server.reads == 1:
                return self.reply(200, resource.read_bytes(), 'W/"initial"')
            return self.reply(200, b"MMB/1\nhome=\nzoom=180\n", '"updated"')
        if self.path != "/settings" or not resource.exists():
            return self.reply(404)
        self.reply(200, resource.read_bytes(), revision())

    def do_PUT(self):
        if not self.authorized():
            return
        if self.path != "/settings":
            return self.reply(403)
        exists = resource.exists()
        if exists and self.headers.get("If-Match") != revision():
            return self.reply(412)
        if not exists and self.headers.get("If-None-Match") != "*":
            return self.reply(428)
        data = self.rfile.read(int(self.headers["Content-Length"]))
        assert b"local-only" not in data
        resource.write_bytes(data)
        # The first PUT deliberately lacks a validator, forcing a GET.
        self.reply(204 if exists else 201, etag=revision() if exists else None)


def revision():
    return '"' + hashlib.sha256(resource.read_bytes()).hexdigest() + '"'


with tempfile.TemporaryDirectory() as directory, HTTPServer(("127.0.0.1", 0), Resources) as server:
    resource = Path(directory, "remote")
    server.reads = 0
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain("test.crt", "test.key")
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        subprocess.run([str(Path(sys.argv[1]).resolve()), f"https://127.0.0.1:{server.server_port}",
                        str(Path("test.crt").resolve())], cwd=directory, timeout=60, check=True)
    finally:
        server.shutdown()
