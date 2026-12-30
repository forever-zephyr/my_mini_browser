"""Exercise the real address field / DOM consumer over HTTP and verified TLS."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
import os
import ssl
import subprocess
import sys
import tempfile
import gzip
import zlib
from page_directory import page_directory


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/form" and self.server.form:
            body = (b'<!doctype html><form method=post action="/page"><input name=count value=7></form>'
                    b'<script>document.forms[0].submit()</script>')
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path != "/page" or self.server.form:
            return self.send_error(404)
        self.render()

    def do_POST(self):
        if not self.server.form or self.path != "/page":
            return self.send_error(404)
        self.server.posts.append(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if self.server.posts != [b"count=7"]:
            return self.send_error(400)
        self.render()

    def render(self):
        self.server.requested = True
        if self.server.attachment:
            body=bytes(range(256))*512
            self.send_response(200)
            self.send_header("Content-Type","application/octet-stream")
            self.send_header("Content-Disposition",'attachment; filename="example.bin"')
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = (b'<!doctype html><meta charset="utf-8"><style>html{background:#00ff00}</style><body><p id=x>7</p><script>'
                b'for(const n of ["mbConsoleLog","mbQuery","mbSendToNative","__setMbQuery__"])'
                b'if(n in globalThis)throw Error("native binding present");'
                b'x.textContent="Result "+6*x.textContent;document.title="Mini-"+x.textContent.slice(7)</script>')
        self.send_response(200)
        encoding = self.server.encoding
        if encoding:
            assert encoding in self.headers.get("Accept-Encoding", "").lower().replace(" ", "").split(",")
            self.send_header("Content-Encoding", encoding)
            if encoding == "br":
                # RFC 7932, one uncompressed meta-block with a four-nibble size.
                assert 0 < len(body) <= 65536
                bits = ((len(body) - 1) << 3) | (1 << 19)
                body = b"\x21\x03" + bits.to_bytes(3, "little") + body + b"\x03"
            else:
                body = gzip.compress(body) if encoding == "gzip" else zlib.compress(body)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Server(HTTPServer):
    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(8)
        if self.tls:
            try:
                sock = self.tls.wrap_socket(sock, server_side=True)
                self.versions.append(sock.version())
            except OSError as exc:
                print("TLS listener error", repr(exc), flush=True)
                self.rejections.append(getattr(exc, 'reason', None) or type(exc).__name__)
                sock.close()
                raise
        return sock, addr


app = Path(sys.argv[1]).resolve()
windows = app.suffix.lower() == ".exe"
ndk = app.name == "page-check"


def check(tls=None, ca=None, encoding=None, attachment=False, wrong_host=False, version=None, form=False):
    with Server(("127.0.0.1", 0), Page) as server:
        server.tls = tls
        server.encoding = encoding
        server.attachment = attachment
        server.form = form
        server.posts = []
        server.rejections = []
        server.versions = []
        server.hellos = []
        if wrong_host:
            tls.set_servername_callback(lambda sock, name, context: server.hellos.append(name))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"{'https' if tls else 'http'}://127.0.0.1:{server.server_port}/{'form' if form else 'page'}"
        env = dict(os.environ)
        env.pop("MMB_CA_FILE", None)
        if ca:
            env["MMB_CA_FILE"] = str(ca.resolve())
        try:
            negative = tls and (not ca or wrong_host)
            cases = [(["--check-http", url], None)] if windows else [(["-d","--timeout", "10", url], b"Result 42")]
            if ndk:
                cases = [([url], None)]
            elif form and not windows:
                cases = [(["--title", "--wait-ms", "1200", url], b"Mini-42")]
            elif not windows and not negative:
                cases.insert(0, (["-d","--title", url], b"Mini-42"))
            for args, expected in cases:
                server.requested = False
                try:
                    proc = subprocess.run([app, *args], timeout=45, env=env, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE if negative and not (windows or ndk) else None)
                finally:
                    if windows and Path("gui-check.log").exists():
                        print(Path("gui-check.log").read_text(errors="replace")[-1500:], flush=True)
                if negative:
                    # Wait until Python has finished processing this connection.
                    # On Windows a peer can reset the socket after checking the
                    # server certificate but before wrap_socket returns.
                    server.shutdown()
                    thread.join()
                    assert not server.requested, "Rejected TLS endpoint received HTTP data"
                    # OpenSSL may finish the handshake before libcurl checks
                    # the host name. Either way the browser must reject it.
                    if wrong_host:
                        print("Host check TLS evidence", server.hellos, server.versions, server.rejections, flush=True)
                        assert server.hellos, "No ClientHello reached the mismatched host"
                    disconnected = windows and wrong_host and any(reason in (
                        "ConnectionResetError", "ConnectionAbortedError", "BrokenPipeError"
                    ) for reason in server.rejections)
                    if not wrong_host or (not server.versions and not disconnected):
                        assert any(reason and ("UNKNOWN_CA" in reason or "CERTIFICATE" in reason)
                                   for reason in server.rejections), server.rejections
                    assert proc.returncode == (5 if windows else 2), proc.returncode
                    if windows:
                        assert "Certificate error panel and retry address verified" in Path("gui-check.log").read_text(errors="replace")
                    if not (windows or ndk):
                        assert b"Network error -207" in proc.stderr, proc.stderr
                        assert b"timed out" not in proc.stderr and not proc.stdout, proc
                    print("Wrong certificate host refused" if wrong_host else "Untrusted TLS certificate refused",
                          server.rejections, flush=True)
                else:
                    assert proc.returncode == 0 and server.requested, (proc.returncode, url)
                    if form:
                        assert server.posts == [b"count=7"], server.posts
                        print("Single POST and rendered form result verified", flush=True)
                    if version:
                        assert set(server.versions) == {version}, server.versions
                        print("Verified TLS negotiation", version, flush=True)
                    if attachment:
                        assert "Binary attachment verified" in Path("gui-check.log").read_text(errors="replace")
                        print("Windows HTTPS attachment bytes verified",flush=True)
                        continue
                    if expected:
                        assert proc.stdout.strip() == expected, proc.stdout[:256]
                    print("Navigation, isolated JS and DOM passed", url, encoding or "identity", flush=True)
        finally:
            if thread.is_alive():
                server.shutdown()
                thread.join()


check()
check(form=True)
with page_directory() as folder, tempfile.TemporaryDirectory() as private:
    cert, key = Path(folder, "root.pem"), Path(private, "root.key")
    subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-keyout", key,
                    "-out", cert, "-days", "1", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"], check=True, stderr=subprocess.PIPE)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    check(tls, cert)
    for encoding in ("gzip", "deflate", "br"):
        check(tls, cert, encoding)
    if windows:
        check(tls, cert, attachment=True)
    check(tls)
    for protocol, expected in ((ssl.TLSVersion.TLSv1_2, "TLSv1.2"), (ssl.TLSVersion.TLSv1_3, "TLSv1.3")):
        exact = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        exact.minimum_version = exact.maximum_version = protocol
        exact.load_cert_chain(cert, key)
        check(exact, cert, version=expected)
    # The client explicitly trusts this certificate, whose SAN contains
    # only a DNS name. The URL still uses the numeric loopback address.
    mismatch = Path(folder, "wrong-host.pem")
    subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-keyout", key,
                    "-out", mismatch, "-days", "1", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost"], check=True, stderr=subprocess.PIPE)
    other = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # Do not write TLS 1.3 session tickets to a client that has already
    # closed the connection after checking this certificate's DNS name.
    other.num_tickets = 0
    other.load_cert_chain(mismatch, key)
    check(other, mismatch, wrong_host=True)
