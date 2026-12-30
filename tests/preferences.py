"""Read and change two synthetic first-party preferences on a fresh loopback site."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Thread
import os
import sys


# Check both document.cookie and the requests arriving at the server. Sorting
# pairs, rather than using a dict, also catches a stale duplicate preference.
document = b'''<!doctype html><meta charset=utf-8><title>Reader</title>
<main>Reading preferences</main>
<script>
(async () => {
  const failures = [];
  function check(step, ...expected) {
    const actual = document.cookie.split(';').map(s => s.trim())
      .filter(s => s.startsWith('mmb_theme=') || s.startsWith('mmb_font='));
    if (actual.sort().join(';') !== expected.sort().join(';')) failures.push(step);
  }
  async function request(step) {
    const response = await fetch('/reader/'+step);
    if (!response.ok || (await response.text()) !== step) throw Error(step);
  }
  check('initial', 'mmb_theme=day');
  document.cookie = 'mmb_font=large; Path=/reader';
  check('add', 'mmb_theme=day', 'mmb_font=large');
  await request('save');
  document.cookie = 'mmb_theme=night; Path=/reader';
  check('theme', 'mmb_theme=night', 'mmb_font=large');
  await request('change');
  check('font', 'mmb_theme=night', 'mmb_font=normal');
  document.cookie = 'mmb_theme=; Path=/reader; Max-Age=0';
  check('remove', 'mmb_font=normal');
  await request('reset');
  check('empty');
  await request('done');
  document.title = failures.length ? 'Prefs-error-'+failures.join('-') : 'Prefs-OK';
})().catch(() => document.title='Prefs-error-exception');
</script>'''

# A second visit follows real document navigations. Leave Path off the font
# setting so the default comes from /reader/book. Max-Age takes precedence
# over Expires irrespective of the order in which the attributes are written.
pages = {
    'start': document,
    'book': b'''<!doctype html><title>Book</title><script>
      document.cookie = 'mmb_font=size=large; Max-Age=300; Expires=Thu, 01 Jan 1970 00:00:00 GMT';
      location.replace('/reader/chapter');
    </script>''',
    'chapter': b'''<!doctype html><title>Chapter</title><script>
      (async () => {
        const prefs = document.cookie.split(';').map(s => s.trim())
          .filter(s => s.startsWith('mmb_theme=') || s.startsWith('mmb_font=')).sort();
        if (prefs.join(';') !== 'mmb_font=size=large;mmb_theme=sepia') throw Error();
        document.cookie = 'mmb_font=; Max-Age=0; Expires=Thu, 31 Dec 2099 00:00:00 GMT';
        const response = await fetch('/reader/revert');
        if (!response.ok || (await response.text()) !== 'revert') throw Error();
        location.replace('/reader/next');
      })().catch(() => document.title='Chapter-error-restore');
    </script>''',
    'next': b'''<!doctype html><title>Next chapter</title><script>
      const stale = document.cookie.split(';').map(s => s.trim())
        .some(s => s.startsWith('mmb_theme=') || s.startsWith('mmb_font='));
      document.title = stale ? 'Chapter-error-reset' : 'Chapter-OK';
    </script>''',
}

expected = {
    'start': [],
    'save': ['mmb_font=large', 'mmb_theme=day'],
    'change': ['mmb_font=large', 'mmb_theme=night'],
    'reset': ['mmb_font=normal'],
    'done': [],
    'book': [],
    'chapter': ['mmb_font=size=large', 'mmb_theme=sepia'],
    'revert': ['mmb_theme=sepia'],
    'next': [],
}
updates = {'start': 'mmb_theme=day', 'change': 'mmb_font=normal', 'reset': 'mmb_font=; Max-Age=0',
           'book': 'mmb_theme=sepia', 'revert': 'mmb_theme=; Max-Age=0'}


class Reader(BaseHTTPRequestHandler):
    def do_GET(self):
        step = self.path.removeprefix('/reader/')
        if step not in expected:
            return self.send_error(404)
        pairs = sorted(pair.strip() for header in self.headers.get_all('Cookie', [])
                       for pair in header.split(';') if pair.strip().startswith(('mmb_theme=', 'mmb_font=')))
        matched = pairs == expected[step]
        self.server.observed.append((step, matched))
        print('Reader preferences', step, 'matches', matched, 'pair count', len(pairs), flush=True)
        body = pages.get(step, step.encode())
        self.send_response(200)
        self.send_header('Content-Type', 'text/html' if step in pages else 'text/plain')
        self.send_header('Cache-Control', 'no-store')
        if step in updates:
            self.send_header('Set-Cookie', updates[step] + '; Path=/reader')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def site():
    with ThreadingHTTPServer(('127.0.0.1', 0), Reader) as server:
        server.observed = []
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()
        assert server.observed == [(step, True) for step in expected], server.observed
        print('First-party preference updates and removal verified in the page and on the wire', flush=True)


if __name__ == '__main__':
    with TemporaryDirectory() as root, site() as server:
        for page, title in [('start', 'Prefs-OK'), ('book', 'Chapter-OK')]:
            url = f'http://127.0.0.1:{server.server_port}/reader/{page}'
            result = run([Path(sys.argv[1]).resolve(), '-d', '--title', '--wait-ms', '2500', '--timeout', '15', url],
                         cwd=root, env=dict(os.environ, HOME=root, XDG_CONFIG_HOME=root),
                         timeout=30, stdout=-1, text=True)
            assert result.returncode == 0 and result.stdout.strip() == title, result
    import preference_profile
    preference_profile.cli(Path(sys.argv[1]).resolve())
