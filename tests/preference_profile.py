"""Exercise persistent, temporary and cleared reader settings in fresh page processes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
import json
import os


theme = 'reader_theme=sand'
font = 'reader_font=larger'
temporary = 'reader_preview=open'
both = sorted([theme, font])
keep = '; Max-Age=600'
remove = '; Max-Age=0'

# Each step checks the first navigation request, then the resulting document.
# Only the loopback site's synthetic layout choices participate in assertions.
# Columns: expected request, HTTP response changes, DOM changes, expected DOM.
steps = {
    'save': ([], [theme+keep, 'reader_hint=shown'], [font+keep, temporary],
             both+[temporary, 'reader_hint=shown']),
    'check': (both, [], [], both),
    'reopen': (both, [], [], both),
    'forget': (both, ['reader_theme='+remove], ['reader_font='+remove], []),
    'empty': ([], [], [], []),
    'preview': (both, [], [temporary], both+[temporary]),
    'kept': (both+[temporary], [], [], both+[temporary]),
    'cleared': ([temporary], [], [], [temporary]),
    'temporary': (both, [], ['reader_font=smaller'], [theme, 'reader_font=smaller']),
    'remaining': ([theme], [], [], [theme]),
    'left': ([], [], [theme+keep], [theme]),
    'right': ([], [], [font+keep], [font]),
}


class Reader(BaseHTTPRequestHandler):
    def do_GET(self):
        stage = self.path.removeprefix('/layout/')
        if stage not in steps:
            return self.send_error(404)
        expected, updates, writes, result = steps[stage]
        actual = sorted(item.strip() for header in self.headers.get_all('Cookie', [])
                        for item in header.split(';') if item.strip().startswith('reader_'))
        valid = actual == expected
        self.server.observed.append((stage, valid))
        print('Reader profile', stage, 'request matches', valid, 'count', len(actual), flush=True)
        if stage in ('left', 'right'):
            self.server.barrier.wait(timeout=25)
        body = f"""<!doctype html><title>Reader</title><script>
          for (const entry of {json.dumps(writes)}) document.cookie = entry+'; Path=/layout';
          const values = document.cookie.split(';').map(x=>x.trim()).filter(x=>x.startsWith('reader_'));
          const seen = JSON.stringify(values.sort());
          const ok = {json.dumps(valid)} && (seen === JSON.stringify({json.dumps(sorted(result))}) ||
            ({json.dumps(stage in ('left', 'right'))} && seen === JSON.stringify({json.dumps(both)})));
          document.title = ok ? 'Layout-{stage}' : 'Layout-error-{stage}';
        </script>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Cache-Control', 'no-store')
        for entry in updates:
            self.send_header('Set-Cookie', entry+'; Path=/layout')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def site():
    with ThreadingHTTPServer(('127.0.0.1', 0), Reader) as server:
        server.observed = []
        server.barrier = Barrier(2)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()
        assert server.observed and all(ok for _, ok in server.observed), server.observed
        print('Reader profile navigation checks passed', len(server.observed), flush=True)


# Start a new instance for every group. A new tab should receive persistent
# choices while the temporary preview belongs only to the original process.
launches = [('save', 'new', 'check'), ('reopen', 'forget'), ('empty', 'save'),
            ('preview', 'cancel', 'kept', 'confirm', 'cleared'), ('empty',)]


def cli(binary):
    with TemporaryDirectory() as root, site() as server:
        def visit(stage, profile='first'):
            folder = Path(root, profile)
            folder.mkdir(exist_ok=True)
            args = [binary, '--config', folder/'profile.mmb']
            if stage == 'clear':
                args += ['--clear-persistent-cookies']
            else:
                args += ['--title', '--timeout', '40', f'http://127.0.0.1:{server.server_port}/layout/{stage}']
            process = run(args, cwd=root, env=dict(os.environ, HOME=root, XDG_CONFIG_HOME=root),
                          timeout=55, stdout=-1, text=True)
            assert process.returncode == 0, (stage, process.returncode)
            if stage != 'clear':
                assert process.stdout.strip() == 'Layout-'+stage, (stage, process.stdout.strip())

        visit('save')
        visit('empty', 'separate')
        visit('reopen')
        visit('forget')
        visit('empty')
        # Both processes begin with an empty jar, then write disjoint keys.
        with ThreadPoolExecutor(2) as workers:
            list(workers.map(visit, ('left', 'right')))
        visit('check')
        visit('temporary')
        visit('remaining')
        visit('save', 'separate')
        visit('clear')
        visit('empty')
        visit('check', 'separate')
        visit('clear', 'separate')
        visit('empty', 'separate')
