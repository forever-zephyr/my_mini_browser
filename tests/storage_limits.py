"""Exercise Blink's synchronous quota separately from the later disk commit."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Event, Thread

warning = '网站数据未保存'
html = r'''<!doctype html><meta charset=utf-8><script>
const stage = "STAGE";
function check(ok, reason) { if (!ok) throw Error(reason); }
function quota(action) {
  try { action(); } catch(e) {
    check(e instanceof DOMException && e.name === "QuotaExceededError", "exception-"+e.name);
    return;
  }
  throw Error("quota-missed");
}
async function exercise() {
  const local = localStorage, session = sessionStorage;
  const key = "草稿", mark = "📒";
  const size = 5 * 1024 * 1024 - key.length - mark.length - "pad".length;
  // Keys and values count UTF-16 code units, even for Latin-1 strings.
  if (stage === "fill") {
    check(local.length === 0 && session.length === 0, "initial");
    local.setItem(key, mark);
    local.setItem("pad", "a".repeat(size));
    quota(() => local.setItem("x", ""));
    quota(() => local.setItem(key, mark+"!"));
    check(local.length === 2 && local.getItem(key) === mark && local.getItem("x") === null, "retained");
    local.setItem(key, "💾");
    session.setItem("tab", "independent");
    check(session.getItem("tab") === "independent", "session");
  } else if (stage === "shrink") {
    check(local.length === 2 && local.getItem(key) === "💾" &&
          local.getItem("pad") === "a".repeat(size) && session.length === 0, "full-restart");
    quota(() => local.setItem("x", ""));
    local.setItem("pad", "a".repeat(size-1));
    local.setItem("x", "");
    quota(() => local.setItem("x", "y"));
    local.removeItem("pad");
    local.removeItem("x");
    local.setItem(key, "saved");
  } else if (stage === "read-large") {
    check(local.length === 1 && local.getItem(key) === "a".repeat(3 * 1024 * 1024), "large-restart");
  } else if (stage === "verified") {
    check(local.length === 2 && local.getItem(key) === "pending" &&
          local.getItem("after") === "retry", "retry-restart");
  } else {
    check(local.length === 1 && local.getItem(key) === "saved", "previous");
    if (stage === "blocked") {
      local.setItem(key, "pending");
      check(local.getItem(key) === "pending", "cache");
      // Start a new task after Blink's checkpoint. Wait for the test host
      // to restore disk access, then make a separate edit in this document.
      await new Promise(resolve => setTimeout(resolve, 100));
      document.title = "Limit-blocked";
      const response = await fetch("/continue");
      check(response.status === 204, "retry-gate");
      local.setItem("after", "retry");
      check(local.getItem(key) === "pending", "lost-edit");
      return "retried";
    }
    if (stage === "large") {
      const value = "a".repeat(3 * 1024 * 1024);
      local.setItem(key, value);
      check(local.getItem(key) === value, "large-cache");
    }
  }
  return stage;
}
exercise().then(result => document.title = "Limit-"+result,
                 e => document.title = "Limit-error-"+e.message);
</script>'''


class Limits(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/continue':
            self.server.waiting.set()
            self.send_response(204 if self.server.resume.wait(150) else 408)
            self.end_headers()
            return
        if self.path not in ('/fill', '/shrink', '/blocked', '/verified', '/saved', '/large', '/read-large'):
            return self.send_error(404)
        stage = self.path[1:]
        self.server.visits.append(stage)
        body = html.replace('STAGE', stage).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def site():
    with ThreadingHTTPServer(('127.0.0.1', 0), Limits) as server:
        server.visits = []
        server.waiting, server.resume = Event(), Event()
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
        finally:
            server.resume.set()
            server.shutdown()
            print('Storage limit documents', server.visits, flush=True)


def linux(exe, root):
    assert os.geteuid() != 0 and os.path.ismount(root)
    assert 0 < os.statvfs(root).f_blocks * os.statvfs(root).f_frsize <= 64 * 1024**2
    directory = root/'LocalStorage'
    with site() as server:
        def load(stage, *flags, failed=False):
            result = subprocess.run([exe, '--title', '--require-landlock', '--timeout', '30',
                                     *flags, '--config', root/'settings.mmb',
                                     f'http://127.0.0.1:{server.server_port}/{stage}'],
                                    capture_output=True, text=True, timeout=40, cwd=root,
                                    env=dict(os.environ, HOME=str(root), XDG_CONFIG_HOME=str(root)))
            print('Linux storage', stage, result.returncode, result.stdout.strip(), result.stderr, flush=True)
            assert result.returncode == 0 and result.stdout.strip() == 'Limit-'+stage, result
            lines = result.stderr.splitlines()
            assert all(re.match(r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \[(mmb|debug)\] ', line) for line in lines), lines
            assert '\x1b' not in result.stderr
            assert sum(line.endswith('[mmb] Warning: website data not saved') for line in lines) == int(failed), lines

        load('fill')
        path, = directory.glob('*.localsto')
        assert path.stat().st_size == 10*1024**2+24
        load('shrink')
        load('saved')
        before = path.read_bytes()
        assert len(before) < 1024
        names = set(directory.iterdir())
        # The replacement needs just over 6 MiB. Leave enough room for a
        # partial write and the page worker's temporary files.
        pad = root/'reserved'
        with pad.open('xb') as stream:
            info = os.statvfs(root)
            os.posix_fallocate(stream.fileno(), 0, info.f_bavail*info.f_frsize - 3*1024**2)
        info = os.statvfs(root)
        print('Limited profile available bytes', info.f_bavail*info.f_frsize, flush=True)
        assert 0 < info.f_bavail*info.f_frsize <= 3*1024**2
        load('large', failed=True)
        load('large', '-d', '-color', failed=True)
        assert path.read_bytes() == before and set(directory.iterdir()) == names
        pad.unlink()
        load('saved')
        load('large')
        assert path.stat().st_size == 6*1024**2+20
        load('read-large')
        assert server.visits == ['fill', 'shrink', 'saved', 'large', 'large', 'saved', 'large', 'read-large']
        print('Quota enforcement, previous file, temporary cleanup and recovery verified', flush=True)


if __name__ == '__main__':
    linux(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
