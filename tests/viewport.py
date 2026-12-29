"""Measure the visual viewport in CSS pixels using a real HTTP document."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import os
import re
import subprocess
import sys

levels = (100, 125, 75, 300, 50, 100)


class Measure(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/viewport':
            return self.send_error(404)
        body = b'''<!doctype html><style>html{overflow:hidden}</style><script>
            const v=window.visualViewport;
            let timer;
            function report() {
              clearTimeout(timer);
              timer=setTimeout(()=>document.title='Viewport-'+Math.round(v.width)+'x'+Math.round(v.height),150);
            }
            window.onresize=v.onresize=report;
            report();
            </script>'''
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def site():
    with ThreadingHTTPServer(('127.0.0.1', 0), Measure) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/viewport'
        finally:
            server.shutdown()


def dimensions(title):
    match = re.search(r'Viewport-(\d+)x(\d+)', title)
    assert match, title
    return tuple(map(int, match.groups()))


def check_zoom(original, current, percent):
    # The view size and the reported CSS dimensions are both rounded.
    print('Viewport at', percent, '%:', current, 'baseline', original, flush=True)
    assert len(original) == len(current) == 2 and min(original) > 0
    for base, size in zip(original, current):
        assert abs(size - base*100/percent) <= 2, (original, current, percent)


if __name__ == '__main__':
    executable = Path(sys.argv[1]).resolve()
    with TemporaryDirectory() as temp, site() as url:
        for percent in levels:
            run = subprocess.run([executable, '--zoom', str(percent), '--wait-ms', '600',
                                  '--title', url], env=dict(os.environ, XDG_CONFIG_HOME=temp),
                                 check=True, timeout=30, stdout=subprocess.PIPE, text=True)
            check_zoom((1280, 800), dimensions(run.stdout), percent)
