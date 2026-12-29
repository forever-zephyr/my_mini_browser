"""Loopback browser navigation and script execution using a real HTTP response."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
import subprocess
import sys


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/page":
            return self.send_error(404)
        self.server.requested = True
        body = (b'<!doctype html><meta charset="utf-8"><body><p id=x>7</p>'
                b'<script>if(typeof mbConsoleLog!=="undefined")throw Error("debug bridge present");x.textContent="Result "+6*x.textContent;document.title="Mini-"+x.textContent.slice(7)</script>')
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


app = Path(sys.argv[1]).resolve()
with HTTPServer(("127.0.0.1", 0), Page) as server:
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/page"
    try:
        if app.suffix.lower() == ".exe":
            cases = [(["--check-http", url], None)]
        else:
            cases = [([url], b"Result 42"), (["--title", url], b"Mini-42")]
        for args, expected in cases:
            server.requested = False
            p = subprocess.run([app, *args], timeout=55, check=True, stdout=subprocess.PIPE)
            assert server.requested, "Navigation never reached the HTTP server"
            if expected:
                assert p.stdout.strip() == expected, p.stdout[:256]
        print("HTTP response, JavaScript and document callback passed")
    finally:
        server.shutdown()
        thread.join()
