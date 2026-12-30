"""Exercise the compressed GUI under two ordinary Windows users on one origin."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
import subprocess


# Repeat the same checks in Windows-managed profiles on the same origin.
# Each launch starts a new process. Check B again after A clears.
sequence = [('a', 'save'), ('b', 'save'), ('a', 'read'), ('b', 'read'),
            ('a', 'clear'), ('b', 'read'), ('a', 'empty'), ('b', 'clear'), ('b', 'empty')]
plan = sequence * 2


class Reader(BaseHTTPRequestHandler):
    def reply(self, code, body=b''):
        self.send_response(code)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def matches(self, path, value):
        cookies = ['reader=' + value] if value else []
        return (self.path == path and self.headers.get_all('Cookie', []) == cookies and
                self.headers['Host'] == f'127.0.0.1:{self.server.server_port}')

    def do_GET(self):
        if self.path == '/favicon.ico':
            return self.reply(404)
        index = len(self.server.finished)
        if self.server.pending or index >= len(plan):
            self.server.errors.append('unexpected navigation')
            return self.reply(409)
        who, stage = plan[index]
        before = who if stage in ('read', 'clear') else ''
        after = who if stage in ('save', 'read') else ''
        if not self.matches('/page', before):
            self.server.errors.append((index, 'initial request'))
            return self.reply(400)
        self.server.pending = (index, after)
        script = f"""<!doctype html><meta charset=utf-8><title>Reading</title><script>
        function verify(id) {{
            if (localStorage.length !== (id ? 1 : 0) ||
                localStorage.getItem('draft') !== (id ? '草稿📒-' + id : null) ||
                document.cookie !== (id ? 'reader=' + id : '')) throw Error('profile');
        }}
        verify('{before}');
        const stage = '{stage}';
        if (stage === 'save') {{
            localStorage.setItem('draft', '草稿📒-{who}');
            document.cookie = 'reader={who}; Max-Age=600; Path=/';
        }} else if (stage === 'clear') {{
            localStorage.clear();
            document.cookie = 'reader=; Max-Age=0; Path=/';
        }}
        verify('{after}');
        const report = new XMLHttpRequest();
        report.open('POST', '/verified/{index}', false);
        report.send('{who}-{stage}');
        if (report.status === 204) document.title = 'Mini-42';
        </script>"""
        self.reply(200, script.encode())

    def do_POST(self):
        if self.server.pending:
            index, after = self.server.pending
            who, stage = plan[index]
            expected = f'{who}-{stage}'.encode()
            if (self.matches(f'/verified/{index}', after) and
                    self.headers.get('Content-Length') == str(len(expected)) and
                    self.rfile.read(len(expected)) == expected):
                self.server.finished.append((who, stage))
                self.server.pending = None
                print('Verified GUI request, draft and reader preference', index, who, stage, flush=True)
                return self.reply(204)
        self.server.errors.append('invalid receipt')
        self.reply(400)


if __name__ == '__main__':
    assert os.environ.get('GITHUB_REF') == 'refs/heads/main' and os.environ.get('RUNNER_OS') == 'Windows'
    with ThreadingHTTPServer(('127.0.0.1', 0), Reader) as server:
        server.errors, server.finished, server.pending = [], [], None
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-File', Path(__file__).with_suffix('.ps1'),
                            '-Port', str(server.server_port), '-Sequence', ''.join(who for who, _ in sequence)], check=True)
        finally:
            server.shutdown()
            thread.join()
            print('Completed GUI checks', server.finished, 'errors', server.errors, flush=True)
        assert server.finished == plan and not server.pending and not server.errors
