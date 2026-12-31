"""Exercise persistent, temporary and cleared reader settings in fresh page processes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from time import sleep
import json
import os


theme = 'reader_theme=sand'
font = 'reader_font=larger'
temporary = 'reader_preview=open'
both = sorted([theme, font])
alternate = 'reader_theme=ink'
changed = 'reader_theme=ocean'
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
    'server': ([], [theme+keep], [], None),
    'reset': ([theme], ['reader_theme='+remove], [], None),
    'short': ([], [theme+'; Max-Age=3'], [], None),
    'left': ([], [], [theme+keep], [theme]),
    'right': ([], [], [font+keep], [font]),
    'other-save': ([], [alternate+keep], [], [alternate]),
    'other-check': ([alternate], [], [], [alternate]),
    'other-change': ([alternate], [], [changed+keep], [changed]),
    'other-changed': ([changed], [], [], [changed]),
    'other-forget': ([changed], ['reader_theme='+remove], [], []),
    'other-empty': ([], [], [], []),
}


def host(stage):
    return 'localhost' if stage.startswith('other-') else '127.0.0.1'


class Reader(BaseHTTPRequestHandler):
    def do_GET(self):
        stage = self.path.removeprefix('/layout/')
        if stage not in steps:
            return self.send_error(404)
        expected, updates, writes, result = steps[stage]
        actual = sorted(item.strip() for header in self.headers.get_all('Cookie', [])
                        for item in header.split(';') if item.strip().startswith('reader_'))
        valid = actual == sorted(expected) and self.headers['Host'].split(':')[0] == host(stage)
        self.server.observed.append((stage, valid))
        print('Reader profile', stage, 'request matches', valid, 'count', len(actual), flush=True)
        if stage in ('left', 'right'):
            self.server.barrier.wait(timeout=self.server.pair_timeout)
        body = f"""<!doctype html><title>Reader</title><script>
          for (const entry of {json.dumps(writes)}) document.cookie = entry+'; Path=/layout';
          const values = document.cookie.split(';').map(x=>x.trim()).filter(x=>x.startsWith('reader_'));
          const seen = JSON.stringify(values.sort());
          const ok = {json.dumps(valid)} && (seen === JSON.stringify({json.dumps(sorted(result or []))}) ||
            ({json.dumps(stage in ('left', 'right'))} && seen === JSON.stringify({json.dumps(both)})));
          document.title = ok ? 'Layout-{stage}' : 'Layout-error-{stage}';
        </script>""".encode()
        if result is None:
            # A plain document must commit the HTTP change even if nothing
            # ever asks for document.cookie before the page process exits.
            title = 'Layout-'+stage if valid else 'Layout-error-'+stage
            body = f'<!doctype html><title>{title}</title>'.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Cache-Control', 'no-store')
        for entry in updates:
            self.send_header('Set-Cookie', entry+'; Path=/layout')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def site(*, pair_timeout=25):
    with ThreadingHTTPServer(('127.0.0.1', 0), Reader) as server:
        server.observed = []
        server.pair_timeout = pair_timeout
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
            ('preview', 'cancel', 'kept', 'confirm', 'cleared'), ('empty', 'server'),
            ('remaining', 'reset'), ('empty',), ('save', 'other-save'),
            ('other-check', 'preview', 'scope-cancel', 'kept', 'scope-confirm', 'cleared', 'other-change'),
            ('empty', 'other-changed', 'other-forget'), ('other-empty',)]


def cli(binary):
    with TemporaryDirectory() as root, site() as server:
        def visit(stage, profile='first'):
            folder = Path(root, profile)
            folder.mkdir(exist_ok=True)
            args = [binary, '--config', folder/'profile.mmb']
            if stage == 'clear':
                args += ['--clear-persistent-cookies']
            else:
                args += ['--title', '--timeout', '40', f'http://{host(stage)}:{server.server_port}/layout/{stage}']
            process = run(args, cwd=root, env=dict(os.environ, HOME=root, XDG_CONFIG_HOME=root),
                          timeout=55, stdout=-1, text=True)
            assert process.returncode == 0, (stage, process.returncode)
            if stage != 'clear':
                assert process.stdout.strip() == 'Layout-'+stage, (stage, process.stdout.strip())

        visit('save')
        synthetic = Path(root, 'first', 'LocalStorage', 'persistent.cookies')
        content = synthetic.read_bytes()
        assert content.startswith(b'MMBC2\n') and content.count(b'\n') == 3
        assert all(row.startswith(b'L\t') for row in content.splitlines()[1:])
        assert b'reader_preview' not in content and b'reader_hint' not in content
        assert (synthetic.stat().st_mode & 0o077) == 0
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
        visit('server')
        visit('remaining')
        visit('reset')
        visit('empty')
        def manage(*args):
            result = run([binary, '--config', Path(root, 'first', 'profile.mmb'), *args],
                         cwd=root, timeout=15, check=True, capture_output=True, text=True)
            assert 'reader_' not in result.stdout+result.stderr
            return result.stdout
        visit('save')
        visit('other-save')
        assert manage('--cookie-scopes') == '127.0.0.1\t2\nlocalhost\t1\n'
        visit('other-check')
        visit('check')
        assert not manage('--clear-cookie-scope', '127.0.0.1')
        assert manage('--cookie-scopes') == 'localhost\t1\n'
        visit('empty')
        visit('other-change')
        visit('other-changed')
        visit('other-forget')
        visit('other-empty')
        assert not manage('--cookie-scopes')
        print('Two-host persistent preferences independently cleared, updated and reopened', flush=True)
        # Verify natural expiry independently of explicit Max-Age=0 removal.
        assert not synthetic.exists()
        visit('short')
        assert synthetic.is_file()
        sleep(4)
        visit('empty')
        assert not synthetic.exists()
        # Legacy rows have no SameSite field. They remain available when
        # directly visiting the site and migrate without changing the value.
        legacy = b'127.0.0.1\tFALSE\t/layout\tFALSE\t4102444800\treader_theme\tsand\n'
        synthetic.write_bytes(b'MMBC1\n'+legacy)
        visit('remaining')
        upgraded = synthetic.read_bytes()
        assert upgraded.startswith(b'MMBC2\nS\t') and upgraded.endswith(b'\treader_theme\tsand\n')
        visit('reset')
        assert not synthetic.exists()
        # A conflicting file in this disposable profile must not be replaced.
        synthetic.write_bytes(b'unrelated')
        visit('save')
        visit('empty')
        assert synthetic.read_bytes() == b'unrelated'
