"""Compare DNS transports on a loopback-only network with a real static CLI."""
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import BaseRequestHandler, StreamRequestHandler, ThreadingTCPServer, ThreadingUDPServer
from struct import pack, unpack
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Thread
import os
import sys

assert os.geteuid() != 0
app = Path(sys.argv[1]).resolve()
queries = []
visits = []
addresses = (1,)


def reply(packet, transport):
    # Our only record is an IPv4 loopback address. Return an empty answer
    # for AAAA and let the actual system resolver select the usable result.
    name = next(name for name in (b"\x04page\x03mmb\x04test\x00", b"\x03mmb\x04test\x00")
                if packet[12:].lower().startswith(name))
    end = 12 + len(name)
    assert packet[4:6] == b"\x00\x01" and packet[12:end].lower() == name, packet
    kind, cls = unpack("!HH", packet[end:end+4])
    assert cls == 1 and kind in (1, 28), kind
    queries.append((transport, kind))
    records = addresses if kind == 1 else ()
    answer = b"".join(pack("!HHHIH4B", 0xc00c, 1, 1, 0, 4, 127, 0, 0, last) for last in records)
    return (packet[:2] + pack("!HHHHH", 0x8180, 1, len(records), 0, 0)
            + packet[12:end+4] + answer)


class Datagram(BaseRequestHandler):
    def handle(self):
        packet, connection = self.request
        connection.sendto(reply(packet, "udp"), self.client_address)


class Stream(StreamRequestHandler):
    def handle(self):
        while header := self.rfile.read(2):
            length, = unpack("!H", header)
            packet = reply(self.rfile.read(length), "tcp")
            self.wfile.write(pack("!H", len(packet)) + packet)


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        visits.append(self.headers["Host"])
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<script>document.title='DNS-'+(7*6)</script>")


with TemporaryDirectory() as folder, ExitStack() as stack:
    address = ("127.0.0.1", 53)
    page = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Page))
    for server in (page, stack.enter_context(ThreadingTCPServer(address, Stream)),
                   stack.enter_context(ThreadingUDPServer(address, Datagram))):
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
    host = f"page.mmb.test:{page.server_port}"

    if sys.argv[2:] == ["partitions"]:
        from storage_partitions import schemeful_sites
        schemeful_sites(app)
        assert ("udp", 1) in queries
        sys.exit(0)
    if sys.argv[2:] == ["cookiecontext"]:
        from cookie_context import schemeful_sites
        schemeful_sites(app)
        assert ("udp", 1) in queries
        sys.exit(0)
    if sys.argv[2:] == ["samesite"]:
        from cookie_navigation import cli
        cli(app, secure=True)
        assert ("udp", 1) in queries
        sys.exit(0)

    def lookup(expected, *flags, denied=False):
        queries.clear()
        visits.clear()
        result = run([app, "-d", "--timeout", "8", "--title", "--allow-tcp-port",
                      str(page.server_port), *flags, "http://" + host + "/"], cwd=folder,
                     env=dict(HOME=folder, LANG="C.UTF-8"), capture_output=True, timeout=12)
        print("Page DNS", flags, "queries", queries, "HTTP", visits, flush=True)
        if denied:
            assert result.returncode == 2 and not result.stdout and not visits, result
            assert (expected, 1) in queries and b"Page --allow-ip rejected connection attempts:" in result.stderr, result
        elif expected is None:
            assert result.returncode == 2 and not result.stdout and b"Network error" in result.stderr, result
            assert not queries and not visits
        else:
            assert result.returncode == 0 and result.stdout == b"DNS-42\n", result
            assert visits == [host] and (expected, 1) in queries
            assert {transport for transport, _ in queries} == {expected}

    lookup("udp")
    lookup(None, "--tcp-only")
    lookup("tcp", "--tcp-only", "--allow-tcp-port", "53")
    print("DNS transport and explicit TCP port 53 verified with no external network")
    lookup("udp", "--allow-ip", "127.0.0.2", denied=True)
    lookup("tcp", "--tcp-only", "--allow-tcp-port", "53", "--allow-ip", "127.0.0.2", denied=True)
    lookup("udp", "--allow-ip", "127.0.0.1")
    addresses = (2, 1)
    lookup("tcp", "--tcp-only", "--allow-tcp-port", "53", "--allow-ip", "127.0.0.1")
    print("Page IP filtering verified after DNS resolution with single and multiple A records")

    # Use the same private DNS and an independent profile to exercise real
    # Set-Cookie domain records across processes, hostnames and ports.
    import cookie_scopes
    addresses = (1,)
    cookie_scopes.check(app)
