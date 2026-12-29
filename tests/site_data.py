"""Exercise actual Web Storage using only synthetic data on a loopback origin."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from threading import Thread


document = r'''<!doctype html><meta charset=utf-8><script>
const stage = "STAGE";
function check(ok, what) { if (!ok) throw new Error(what); }
try {
  const local = window.localStorage, session = window.sessionStorage;
  const text = "我的购物单 📒\n待办 42";
  check(session.getItem("tab") === (stage === "reload" ? "first" : null), "tab");
  if (stage === "write" || stage === "empty") {
    check(local.length === 0, "not-empty");
  } else {
    check(local.getItem("草稿") === text, "draft");
    check(local.getItem("blank") === "", "blank");
    check(local.getItem("discard") === null, "removed");
  }
  if (stage === "write") {
    local.setItem("草稿", "first");
    local.setItem("草稿", text);
    local.setItem("blank", "");
    local.setItem("discard", "temporary");
    local.removeItem("discard");
    session.setItem("tab", "first");
    check(local.length === 2 && local.getItem("草稿") === text &&
          session.getItem("tab") === "first", "write");
  } else if (stage === "second") {
    session.setItem("tab", "second");
    local.setItem("theme", "night");
  } else if (stage === "resume") {
    check(local.getItem("theme") === "night", "second-tab");
  } else if (stage === "clear") {
    local.clear();
    check(local.length === 0, "clearing");
  }
  document.title = "Storage-" + stage;
} catch (e) { document.title = "Storage-error-" + stage + "-" + e.message; }
</script>'''


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ('/write', '/read', '/second', '/resume', '/clear', '/empty'):
            return self.send_error(404)
        stage = self.path[1:]
        if stage == 'write' and self.server.visits:
            stage = 'reload'
        self.server.visits.append(stage)
        body = document.replace('STAGE', stage).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def site():
    with ThreadingHTTPServer(('127.0.0.1', 0), Site) as server:
        server.visits = []
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
        finally:
            server.shutdown()
            print('Storage documents requested', server.visits, flush=True)


def linux(exe, delay):
    with TemporaryDirectory() as name, site() as server:
        root = Path(name)
        def load(stage, profile='one'):
            result = run([exe, '--title', '--timeout', '15', '--require-landlock',
                          '--wait-ms', str(delay if stage in ('write', 'clear') else 0),
                          '--config', str(root/profile/'settings.mmb'),
                          f'http://127.0.0.1:{server.server_port}/{stage}'],
                         env=dict(os.environ, HOME=name, XDG_CONFIG_HOME=name),
                         cwd=name, timeout=25, text=True, stdout=-1)
            print('Linux Web Storage', delay, profile, stage, result.returncode, result.stdout.strip(),
                  'files', [p.stat().st_size for p in (root/profile/'LocalStorage').glob('*.localsto')],
                  flush=True)
            assert result.returncode == 0 and result.stdout.strip() == 'Storage-'+stage, result

        load('write')
        load('empty', 'two')
        load('read')
        load('clear')
        load('empty')
        assert server.visits == ['write', 'empty', 'read', 'clear', 'empty']


if __name__ == '__main__':
    errors = []
    for delay in (0, 2200):
        try:
            linux(Path(sys.argv[1]).resolve(), delay)
        except AssertionError as error:
            errors.append((delay, error))
    assert not errors, errors
