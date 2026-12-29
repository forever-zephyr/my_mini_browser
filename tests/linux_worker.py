"""Exercise the CLI supervisor while the real page loader is in HTTP I/O."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic
import os
import re
import signal
import subprocess
import sys


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/ok':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            self.wfile.write(b"<script>document.title='Ready-'+(6*7)</script>")
            return
        self.send_response(200)
        self.send_header('Content-Disposition', 'attachment; filename=ignored.bin')
        self.send_header('Content-Length', '1048576')
        self.end_headers()
        self.wfile.write(bytes(8192))
        self.server.started.set()
        self.server.finish.wait(15)


app = Path(sys.argv[1]).resolve()
with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, TemporaryDirectory() as temp:
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    env = dict(os.environ, XDG_CONFIG_HOME=temp, MMB_DAV_PASSWORD='unused-test-value')
    dest = Path(temp)/'chosen.bin'
    try:
        for sig, reason in [(signal.SIGKILL, b'terminated by signal'), (signal.SIGSTOP, b'timed out')]:
            server.started, server.finish = Event(), Event()
            start = monotonic()
            proc = subprocess.Popen([app, '-d', '--timeout', '5', '--download', dest, origin+'/hold'],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=temp)
            try:
                assert server.started.wait(7), ('HTTP transfer did not start', proc.poll())
                children = Path(f'/proc/{proc.pid}/task/{proc.pid}/children').read_text().split()
                assert len(children) == 1, children
                pid = int(children[0])
                renderer = Path(f'/proc/{pid}')
                assert b'--page-worker' in (renderer/'cmdline').read_bytes()
                environment = (renderer/'environ').read_bytes().split(b'\0')
                assert not any(v.startswith((b'MMB_DAV_PASSWORD=', b'HOME=')) for v in environment)
                assert re.search(r'(?m)^NoNewPrivs:\s+1$', (renderer/'status').read_text())
                assert str(dest).encode() not in (renderer/'cmdline').read_bytes()
                os.kill(pid, sig)
                out, err = proc.communicate(timeout=9)
                elapsed = monotonic()-start
                assert proc.returncode == 2 and not out and reason in err, (proc.returncode, out, err)
                assert re.search(rb'(?m)^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d .*'+reason, err)
                assert not renderer.exists() and not dest.exists() and not list(Path(temp).glob('chosen.bin.*'))
                if sig == signal.SIGSTOP:
                    assert 4.5 <= elapsed < 9, elapsed
                print('Page worker reaped, no partial attachment', sig.name, round(elapsed, 2), flush=True)
            finally:
                server.finish.set()
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
        result = subprocess.run([app, '-d', '--require-landlock', '--title', origin+'/ok'], env=env, cwd=temp,
                                capture_output=True, timeout=12)
        assert result.returncode == 0 and result.stdout == b'Ready-42\n', result
        assert b'Page file restrictions enabled, Landlock ABI' in result.stderr, result
        print('A fresh Landlock-restricted invocation returned the script title after both failures', flush=True)
        private = Path(temp)/'redirected'
        private.mkdir()
        (private/'LocalStorage').symlink_to(Path(temp), target_is_directory=True)
        refused = subprocess.run([app, '--config', private/'settings.mmb', '--require-landlock', origin+'/ok'],
                                 env=env, cwd=temp, capture_output=True, timeout=12)
        assert refused.returncode == 2 and not refused.stdout and b'page file rule target' in refused.stderr, refused
        print('Page startup rejected a redirected writable storage directory', flush=True)
    finally:
        server.shutdown()
