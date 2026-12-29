"""Render a redirected document and check asynchronous DOM changes and resources."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import base64
import os
import subprocess
import sys
import tempfile

html = """<!doctype html><meta charset="UTF-8"><title>Initial</title>
<link rel="stylesheet" href="/screen.css">
<body><p id="message">Loading</p><p class="secret">invisible</p>
<img alt="" id="pixel" src="/pixel.png"><script src="/page.js"></script>"""
script = """window.addEventListener('load', () => setTimeout(() => {
  const pixel = document.getElementById('pixel');
  if (pixel.naturalWidth !== 1 || pixel.naturalHeight !== 1) return;
  document.getElementById('message').textContent = '动态正文 ' + (7 * 6);
  document.title = '脚本和图片 ' + (6 * 7);
}, 120));"""
resources = {
    "/doc": ("text/html; charset=utf-8", html.encode()),
    "/screen.css": ("text/css", b".secret { display:none }"
                    b"@font-face{font-family:TestRemote;src:url('/missing.woff2');font-display:swap}"
                    b"body{font-family:TestRemote,missing-family,sans-serif}"),
    "/page.js": ("application/javascript; charset=utf-8", script.encode()),
    "/pixel.png": ("image/png", base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")),
}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.paths.add(self.path)
        if self.path == "/start":
            self.send_response(302)
            self.send_header("Location", "/doc")
            self.end_headers()
            return
        if self.path not in resources:
            return self.send_error(404)
        mime, body = resources[self.path]
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


app = Path(sys.argv[1]).resolve()
with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server, tempfile.TemporaryDirectory() as folder:
    url = f"http://127.0.0.1:{server.server_port}/start"
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        for args, expected in [(["--title"], "脚本和图片 42"), ([], "动态正文 42")]:
            server.paths = set()
            run = subprocess.run([app, "--wait-ms", "1400", "--timeout", "12", *args, url],
                                 env=dict(os.environ, XDG_CONFIG_HOME=folder), timeout=25,
                                 stdout=subprocess.PIPE, text=True)
            assert run.returncode == 0 and run.stdout.strip() == expected, (run, server.paths)
            assert set(resources) | {"/start", "/missing.woff2"} <= server.paths, server.paths
        print("Redirect, UTF-8, CSS, PNG decode, external JS and delayed DOM extraction passed", flush=True)
    finally:
        server.shutdown()
