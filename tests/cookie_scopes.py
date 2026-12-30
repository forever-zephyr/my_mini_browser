"""Check host-only and domain preferences in the disposable DNS namespace."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Thread
import json


class Layout(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/layout':
            return self.send_error(404)
        host, before, updates, after = self.server.step
        actual = sorted(pair.strip() for header in self.headers.get_all('Cookie', [])
                        for pair in header.split(';') if pair.strip())
        matched = self.headers['Host'] == f'{host}:{self.server.server_port}' and actual == sorted(before)
        self.server.matches.append(matched)
        body = f"""<!doctype html><title>Reading</title><script>
            const actual = document.cookie.split(';').map(pair => pair.trim()).filter(Boolean).sort();
            document.title = {json.dumps(matched)} &&
                JSON.stringify(actual) === JSON.stringify({json.dumps(sorted(after))})
                ? 'Layout-OK' : 'Layout-mismatch';
            </script>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Cache-Control', 'no-store')
        for update in updates:
            self.send_header('Set-Cookie', update+'; Max-Age=600; Path=/')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def check(app):
    parent, sub = 'mmb.test', 'page.mmb.test'
    theme, page, shared = 'reader_font=large', 'reader_font=small', 'reader_theme=sand'
    with TemporaryDirectory() as folder, ThreadingHTTPServer(('127.0.0.1', 0), Layout) as first, \
            ThreadingHTTPServer(('127.0.0.1', 0), Layout) as second:
        for server in (first, second):
            Thread(target=server.serve_forever, daemon=True).start()

        def invoke(*options):
            result = run([app, '--config', Path(folder, 'settings.mmb'), *options], cwd=folder,
                         env=dict(HOME=folder, LANG='C.UTF-8'), text=True, capture_output=True, timeout=20)
            assert result.returncode == 0 and 'reader_' not in result.stdout+result.stderr, options
            return result.stdout

        def visit(server, host, before, updates=(), after=None):
            server.step = host, before, updates, before if after is None else after
            server.matches = []
            result = invoke('--title', '--timeout', '12', '--allow-ip', '127.0.0.1',
                            f'http://{host}:{server.server_port}/layout')
            assert result == 'Layout-OK\n' and server.matches == [True], (host, result, server.matches)

        try:
            visit(first, parent, [], [theme, shared+'; Domain=mmb.test'], [theme, shared])
            visit(first, sub, [shared], [page], [shared, page])
            visit(second, parent, [theme, shared])
            visit(second, sub, [shared, page])
            assert invoke('--cookie-scopes') == '.mmb.test\t1\nmmb.test\t1\npage.mmb.test\t1\n'
            assert not invoke('--clear-cookie-scope', parent)
            visit(first, parent, [shared])
            visit(second, sub, [shared, page])
            assert not invoke('--clear-cookie-scope', '.mmb.test')
            assert invoke('--cookie-scopes') == 'page.mmb.test\t1\n'
            visit(first, sub, [page])
            visit(second, parent, [])
            assert not invoke('--clear-cookie-scope', sub)
            visit(second, sub, [])
            assert not invoke('--cookie-scopes')
            print('Nine HTTP and DOM checks verified parent, domain and child preferences on two ports', flush=True)
        finally:
            first.shutdown()
            second.shutdown()
