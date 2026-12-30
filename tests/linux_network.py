"""Check the installed page policy with two live servers and the linked CLI."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Thread
import os
import socket
import sys


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.visits.append(self.path)
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", other_url + "/title")
            self.end_headers()
            return
        pages = {
            "/title": "<script>document.title='Direct-'+(6*7)</script>",
            "/fetch": f"""<title>Pending</title><script>
                fetch('{other_url}/value').then(r=>r.text()).then(
                    value=>document.title='Fetch-'+value,
                    ()=>document.title='Blocked');
                </script>""",
            "/value": "42",
        }
        if self.path not in pages:
            return self.send_error(404)
        body = pages[self.path].encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain" if self.path == "/value" else "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)


class Endpoint(ThreadingHTTPServer):
    def get_request(self):
        peer = super().get_request()
        self.connections += 1
        return peer


class IPv6(Endpoint):
    address_family = socket.AF_INET6


app = Path(sys.argv[1]).resolve()
with TemporaryDirectory() as temp, ThreadingHTTPServer(("127.0.0.1", 0), Site) as first, \
        ThreadingHTTPServer(("127.0.0.1", 0), Site) as other:
    for server in (first, other):
        server.visits = []
        Thread(target=server.serve_forever, daemon=True).start()
    a, b = first.server_port, other.server_port
    first_url, other_url = f"http://127.0.0.1:{a}", f"http://127.0.0.1:{b}"

    def visit(url, ports, expected, *, tcp_only=False, rules=(), denied=False):
        flags = [item for port in ports for item in ("--allow-tcp-port", str(port))]
        for rule in rules:
            flags.extend(["--allow-ip", rule])
        if tcp_only:
            flags.append("--tcp-only")
        if url.endswith("/fetch"):
            flags.extend(["--wait-ms", "800"])
        result = run([app, "-d", "--title", "--timeout", "8", *flags, url], cwd=temp,
                     env=dict(os.environ, XDG_CONFIG_HOME=temp), capture_output=True, timeout=12)
        if expected is None:
            assert result.returncode == 2 and not result.stdout and b"Network error" in result.stderr, result
        else:
            assert result.returncode == 0 and result.stdout == expected + b"\n", result
        count = str(len(set(ports))) if ports else "unrestricted"
        assert ("outbound TCP ports: "+count).encode() in result.stderr, result
        assert b"signals and abstract Unix socket connections scoped" in result.stderr, result
        assert (b"Page network sockets restricted to TCP" in result.stderr) == tcp_only, result
        assert (b"Page IP rules:" in result.stderr) == bool(rules), result
        assert (b"Page --allow-ip rejected connection attempts:" in result.stderr) == denied, result

    try:
        visit(first_url+"/title", (a, a), b"Direct-42")
        visit(other_url+"/title", (a,), None)
        visit(first_url+"/redirect", (a,), None)
        visit(first_url+"/fetch", (a,), b"Blocked")
        assert first.visits == ["/title", "/redirect", "/fetch"] and other.visits == []
        print("Only the selected TCP port received requests, including redirect and Fetch checks", flush=True)
        visit(other_url+"/title", (b,), b"Direct-42")
        visit(first_url+"/redirect", (a, b), b"Direct-42")
        visit(first_url+"/fetch", (b, a), b"Fetch-42")
        visit(first_url+"/fetch", (), b"Fetch-42")
        assert first.visits[3:] == ["/redirect", "/fetch", "/fetch"]
        assert other.visits == ["/title", "/title", "/value", "/value"]
        print("Both listed ports and the unrestricted default verified with real HTTP responses", flush=True)
        first.visits.clear()
        other.visits.clear()
        visit(first_url+"/title", (), b"Direct-42", tcp_only=True)
        visit(first_url+"/redirect", (a,), None, tcp_only=True)
        visit(first_url+"/fetch", (a,), b"Blocked", tcp_only=True)
        assert first.visits == ["/title", "/redirect", "/fetch"] and not other.visits
        visit(first_url+"/redirect", (a, b), b"Direct-42", tcp_only=True)
        visit(first_url+"/fetch", (a, b), b"Fetch-42", tcp_only=True)
        assert other.visits == ["/title", "/value"]
        print("TCP-only direct navigation, redirect and Fetch verified with and without a port list", flush=True)
        # Same port, two independently listening addresses. Count accepted
        # connections as well as requests, even when the document fails.
        with Endpoint(("127.0.0.2", a), Site) as peer, IPv6(("::1", 0), Site) as ipv6:
            for server in (peer, ipv6):
                server.visits = []
                server.connections = 0
                Thread(target=server.serve_forever, daemon=True).start()
            try:
                other_url = f"http://127.0.0.2:{a}"
                one = ("127.0.0.1",)
                visit(first_url+"/title", (a,), b"Direct-42", rules=one)
                visit(other_url+"/title", (a,), None, rules=one, denied=True)
                visit(first_url+"/redirect", (a,), None, rules=one, denied=True)
                visit(first_url+"/fetch", (a,), b"Blocked", tcp_only=True,
                      rules=("127.0.0.0/31",), denied=True)
                assert peer.connections == 0 and not peer.visits
                visit(first_url+"/redirect", (a,), b"Direct-42", rules=("127.0.0.0/30",))
                visit(first_url+"/fetch", (a,), b"Fetch-42", tcp_only=True,
                      rules=("127.0.0.1", "127.0.0.2"))
                visit(other_url+"/title", (a,), b"Direct-42", rules=("::ffff:127.0.0.2",))
                assert peer.visits == ["/title", "/value", "/title"]
                print("IP rules stopped same-port direct, redirect and Fetch connections before accept", flush=True)
                v6 = f"http://[::1]:{ipv6.server_port}/title"
                visit(v6, (), None, rules=("0.0.0.0/0",), denied=True)
                assert ipv6.connections == 0
                visit(v6, (), b"Direct-42", rules=("::1",))
                visit(v6, (ipv6.server_port,), b"Direct-42", rules=("::/127",), tcp_only=True)
                assert ipv6.visits == ["/title", "/title"]
                print("IPv6 loopback HTTP verified with literal, prefix and IPv4-only denial", flush=True)
            finally:
                peer.shutdown()
                ipv6.shutdown()
        if len(sys.argv) == 3:
            first.visits.clear()
            launcher = Path(sys.argv[2]).resolve()
            for flags in ([], ["--tcp-only"]):
                result = run([launcher, app, "--title", *flags, first_url+"/title"], cwd=temp,
                             env=dict(os.environ, XDG_CONFIG_HOME=temp), capture_output=True, timeout=12)
                if not flags:
                    assert result.returncode == 0 and result.stdout == b"Direct-42\n", result
                else:
                    assert result.returncode == 2 and not result.stdout, result
                    assert b"Cannot install --tcp-only" in result.stderr and b"Loading page" not in result.stderr, result
                assert first.visits == ["/title"], first.visits
            print("Denied filter installation stopped TCP-only before HTTP without changing default browsing")
    finally:
        first.shutdown()
        other.shutdown()
