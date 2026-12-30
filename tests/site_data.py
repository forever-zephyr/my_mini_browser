"""Exercise actual Web Storage using only synthetic data on a loopback origin."""
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Thread


document = r'''<!doctype html><meta charset=utf-8><script>
const stage = "STAGE";
function check(ok, what) { if (!ok) throw new Error(what); }
try {
  const local = window.localStorage, session = window.sessionStorage;
  const text = "我的购物单 📒\n待办 42";
  const tab = ["reload", "merge"].includes(stage) ? "first" : stage === "remove" ? "second" : null;
  check(session.getItem("tab") === tab, "tab");
  function watch(key, oldValue, newValue, path, title) {
    addEventListener("storage", e => {
      if (e.key !== key) return;
      const ok = e.url === location.origin+path && e.storageArea === local &&
        e.oldValue === oldValue && e.newValue === newValue &&
        (key === null ? local.length === 0 : local.getItem(key) === newValue);
      document.title = ok ? "Storage-"+title : "Storage-error-event-"+key;
    });
  }
  if (stage === "write" || stage === "empty" || stage === "manage") {
    check(local.length === 0, "not-empty");
  } else {
    check(local.getItem("草稿") === text, "draft");
    check(local.getItem("blank") === "", "blank");
    check(local.getItem("discard") === null, "removed");
  }
  if (stage === "manage" || stage === "observe") {
    if (stage === "manage") {
      local.setItem("草稿", text);
      local.setItem("blank", "");
    }
    session.setItem("keep", stage);
    addEventListener("storage", e => {
      const ok = e.storageArea === local && e.url === location.origin + "/" &&
        e.key === null && e.oldValue === null && e.newValue === null &&
        local.length === 0 && session.getItem("keep") === stage;
      document.title = ok ? "Storage-clean-"+stage : "Storage-error-management";
    });
  } else if (stage === "write") {
    local.setItem("草稿", "first");
    local.setItem("草稿", text);
    local.setItem("blank", "");
    local.setItem("discard", "temporary");
    local.removeItem("discard");
    session.setItem("tab", "first");
    check(local.length === 2 && local.getItem("草稿") === text &&
          session.getItem("tab") === "first", "write");
  } else if (stage === "reload") {
    watch("theme", null, "night", "/second", "changed");
  } else if (stage === "second") {
    watch("paper", null, "grid", "/merge", "synced");
    session.setItem("tab", "second");
    local.setItem("theme", "night");
  } else if (stage === "merge") {
    check(local.getItem("theme") === "night", "live-theme");
    watch("bookmark", "42", null, "/remove", "removed");
    local.setItem("paper", "grid");
    local.setItem("bookmark", "42");
  } else if (stage === "remove") {
    check(local.getItem("paper") === "grid" && local.getItem("bookmark") === "42", "live-paper");
    local.removeItem("bookmark");
  } else if (stage === "resume") {
    watch(null, null, null, "/clear", "erased");
    check(local.getItem("theme") === "night", "second-tab");
    check(local.getItem("paper") === "grid", "first-tab");
    check(local.getItem("bookmark") === null, "live-removed");
  } else if (stage === "left" || stage === "right") {
    // Both processes must have read the old data before either can modify it.
    const both = new XMLHttpRequest();
    both.open("GET", "/ready", false);
    both.send();
    check(both.status === 204, "barrier");
    local.setItem(stage, stage + "-saved");
  } else if (stage === "both") {
    for (const k of ["left", "right"]) check(local.getItem(k) === k+"-saved", k);
    local.setItem("", "零\u0000一");
    local.setItem("marker", "--mb-sep--\n");
    local.setItem("sentinel", "--mb-ept--");
    local.setItem("unit", "\ud800");
  } else if (stage === "special") {
    check(local.getItem("") === "零\u0000一", "empty-key");
    check(local.getItem("marker") === "--mb-sep--\n", "separator");
    check(local.getItem("sentinel") === "--mb-ept--", "sentinel");
    check(local.getItem("unit") === "\ud800", "utf16");
  } else if (stage === "clear") {
    local.clear();
    check(local.length === 0, "clearing");
  }
  document.title = "Storage-" + stage;
} catch (e) { document.title = "Storage-error-" + stage + "-" + e.message; }
</script>'''


live_document = r'''<!doctype html><meta charset=utf-8><script>
const stage = "STAGE";
const key = "当前页码";
const turns = TURNS;
try {
  const local = window.localStorage, session = window.sessionStorage;
  const value = () => local.getItem(key);
  if (stage === "turn-a" || stage === "turn-b") {
    const first = stage === "turn-a";
    const peer = first ? "turn-b" : "turn-a";
    if (local.length !== (first ? 0 : 1) || value() !== (first ? null : "0"))
      throw new Error("seed");
    session.setItem("owner", stage);
    let next = first ? 1 : 2, failed = false;
    addEventListener("storage", e => {
      if (failed) return;
      if (e.url !== location.origin+"/"+peer || e.storageArea !== local || e.key !== key ||
          e.oldValue !== String(next-1) || e.newValue !== String(next) || value() !== e.newValue ||
          session.getItem("owner") !== stage || next > turns) {
        failed = true;
        document.title = "Storage-error-turn-"+next;
        return;
      }
      if (next < turns) local.setItem(key, String(next+1));
      if (next >= turns-1) document.title = "Storage-"+stage+"-done";
      else if ((next + Number(first)) % 128 === 0) document.title = "Storage-"+stage+"-at-"+next;
      next += 2;
    });
    local.setItem(key, first ? "0" : "1");
    document.title = "Storage-"+stage;
  } else if (stage === "checkpoint") {
    if (value() !== String(turns) || local.length !== 1 || session.length !== 0) throw new Error("checkpoint");
    document.title = "Storage-checkpoint-"+turns;
  } else if (stage === "winner") {
    if (!["a","b"].includes(value()) || session.getItem("owner") !== null) throw new Error("restart");
    document.title = "Storage-winner-"+value();
  } else {
    const writer = stage.slice(-1);
    const peer = writer === "a" ? "b" : "a";
    if (value() !== String(turns) || session.getItem("owner") !== "turn-"+writer) throw new Error("old");
    // Both independent pages have read the final value before either can replace it.
    const ready = new XMLHttpRequest();
    ready.open("GET", "/ready", false);
    ready.send();
    if (ready.status !== 204) throw new Error("barrier");
    addEventListener("storage", e => {
      const ok = e.key === key && e.storageArea === local && e.url === location.origin+"/race-"+peer &&
          e.newValue === peer && value() === peer && session.getItem("owner") === "turn-"+writer;
      document.title = ok ? "Storage-result-"+value() : "Storage-error-race-event";
    });
    local.setItem(key, writer);
    document.title = "Storage-result-"+value();
  }
} catch (e) { document.title = "Storage-error-"+stage+"-"+e.message; }
</script>'''


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/ready':
            self.server.barrier.wait(timeout=10)
            self.send_response(204)
            self.end_headers()
            return
        live = self.path in ('/turn-a', '/turn-b', '/checkpoint', '/race-a', '/race-b', '/winner')
        if not live and self.path not in ('/write', '/seed', '/read', '/second', '/merge', '/resume', '/clear', '/empty',
                             '/left', '/right', '/both', '/special', '/remove', '/manage', '/observe'):
            return self.send_error(404)
        stage = self.path[1:]
        if stage == 'seed':
            stage = 'write'
        elif stage == 'write' and self.server.visits:
            stage = 'reload'
        self.server.visits.append(stage)
        page = live_document.replace('TURNS', str(self.server.turns)) if live else document
        body = page.replace('STAGE', stage).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def site(host='127.0.0.1', *, turns=40):
    assert isinstance(turns, int) and turns >= 2 and turns % 2 == 0
    with ThreadingHTTPServer((host, 0), Site) as server:
        server.turns = turns
        server.visits = []
        server.barrier = Barrier(2)
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
        finally:
            server.shutdown()
            print('Storage documents requested', server.visits, flush=True)


def linux(exe, delay):
    with TemporaryDirectory() as name, site() as server:
        root = Path(name)
        def load(stage, profile='one', port=server.server_port):
            result = run([exe, '--title', '--timeout', '15', '--require-landlock',
                          '--wait-ms', str(delay if stage in ('write', 'clear') else 0),
                          '--config', str(root/profile/'settings.mmb'),
                          f'http://127.0.0.1:{port}/{stage}'],
                         env=dict(os.environ, HOME=name, XDG_CONFIG_HOME=name),
                         cwd=name, timeout=25, text=True, stdout=-1)
            print('Linux Web Storage', delay, profile, stage, result.returncode, result.stdout.strip(),
                  'files', [p.stat().st_size for p in (root/profile/'LocalStorage').glob('*.localsto')],
                  flush=True)
            expected = 'write' if stage == 'seed' else stage
            assert result.returncode == 0 and result.stdout.strip() == 'Storage-'+expected, result

        def manage(*args):
            result = run([exe, '--config', str(root/'one'/'settings.mmb'), *args],
                         capture_output=True, text=True, timeout=10, check=True)
            return result.stdout

        load('write')
        load('empty', 'two')
        with site() as foreign:
            load('empty', port=foreign.server_port)
            assert foreign.visits == ['empty']
        load('read')
        assert server.visits == ['write', 'empty', 'read']
        if not delay:
            path, = (root/'one'/'LocalStorage').glob('*.localsto')
            # Legacy format from the fixed upstream. A read alone must not
            # rewrite it. First successful mutations migrate the document.
            sep = b'--mb-sep--\n'
            old = sep.join(['草稿'.encode(), '我的购物单 📒\n待办 42'.encode(),
                             b'blank', b'--mb-ept--', b''])
            path.write_bytes(old)
            load('read')
            assert path.read_bytes() == old
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(load, ('left', 'right')))
            assert sorted(server.visits[4:]) == ['left', 'right']
            assert path.read_bytes().startswith(b'\xffMMBLS1\n')
            load('both')
            load('special')
            print('Legacy data, concurrent writers and UTF-16 round trip verified', flush=True)
        load('clear')
        load('empty')
        assert server.visits[-2:] == ['clear', 'empty']
        assert not list((root/'one'/'LocalStorage').glob('*.localsto'))
        if not delay:
            with site() as first, site() as second:
                a, b = (f'http://127.0.0.1:{s.server_port}' for s in (first, second))
                manage('--bookmark', a+'/read')
                load('write', port=first.server_port)
                load('write', port=second.server_port)
                load('seed', 'two', first.server_port)
                usage = dict(line.split('\t') for line in manage('--site-data').splitlines())
                assert set(usage) == {a, b} and all(int(v)>0 for v in usage.values()), usage
                manage('--clear-site-data', a)
                assert manage('--site-data') == b+'\t'+usage[b]+'\n'
                assert manage('--list') == a+'/read\n'
                load('empty', port=first.server_port)
                load('read', port=second.server_port)
                load('read', 'two', first.server_port)
                assert first.visits == ['write', 'write', 'empty', 'read']
                assert second.visits == ['write', 'read']
                print('CLI cleared one real origin, retained other port, profile and bookmark', flush=True)


if __name__ == '__main__':
    errors = []
    for delay in (0, 2200):
        try:
            linux(Path(sys.argv[1]).resolve(), delay)
        except AssertionError as error:
            errors.append((delay, error))
    assert not errors, errors
