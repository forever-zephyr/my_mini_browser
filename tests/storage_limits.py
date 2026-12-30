"""Exercise Blink's synchronous quota separately from the later disk commit."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Barrier, Event, Thread

warning = '网站数据未保存'
embedded = r'''<!doctype html><meta charset=utf-8><script>
const host = "http://127.0.0.1:PEERPORT";
function report(value) {
  setTimeout(() => parent.postMessage(value, host), 100);
}
try {
  const local = localStorage;
  if (location.pathname.startsWith("/frame-idle")) {
    const read = location.pathname === "/frame-idle-read";
    if (!read) local.setItem("manual", "child-only");
    report(local.length === 3 && local.getItem("草稿") === "child" &&
           local.getItem("after") === "child-retry" &&
           local.getItem("manual") === "child-only" ? "idle" : "idle-data");
  } else if (location.pathname === "/frame-read") {
    report(local.length === 2 && local.getItem("草稿") === "child" &&
           local.getItem("after") === "child-retry" ? "verified" : "bad-restart");
  } else {
    if (local.length) throw Error("not-empty");
    local.setItem("草稿", "child");
    addEventListener("message", event => {
      if (event.origin !== host || event.source !== parent || event.data !== "retry") return;
      local.setItem("after", "child-retry");
      report(local.getItem("草稿") === "child" ? "retried" : "lost-edit");
    });
    report("waiting");
  }
} catch (e) { report(e.name); }
</script>'''

html = r'''<!doctype html><meta charset=utf-8><body><script>
const stage = "STAGE";
const peer = "http://127.0.0.1:PEERPORT";
const frame = document.createElement("iframe");
function exchange(expected, action) {
  return new Promise((resolve, reject) => {
    function listen(event) {
      if (event.origin !== peer || event.source !== frame.contentWindow) return;
      removeEventListener("message", listen);
      if (event.data === expected) resolve();
      else reject(Error("frame-"+event.data));
    }
    addEventListener("message", listen);
    action();
  });
}
function openFrame(path) {
  frame.src = peer+path;
  document.body.appendChild(frame);
}
function check(ok, reason) { if (!ok) throw Error(reason); }
function quota(action) {
  try { action(); } catch(e) {
    check(e instanceof DOMException && e.name === "QuotaExceededError", "exception-"+e.name);
    return;
  }
  throw Error("quota-missed");
}
async function waitForDialog(path = "/guard-ready") {
  // Do not hold one network request across multiple emulator UI actions.
  for (;;) {
    const response = await fetch(path, {cache: "no-store"});
    if (response.status === 204) return;
    check(response.status === 200, "guard-gate");
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
}
async function exercise() {
  const local = localStorage, session = sessionStorage;
  const key = "草稿", mark = "📒";
  const size = 5 * 1024 * 1024 - key.length - mark.length - "pad".length;
  // Keys and values count UTF-16 code units, even for Latin-1 strings.
  if (stage === "seed") {
    check(local.length === 0, "fresh");
    local.setItem(key, "saved");
  } else if (stage === "guard") {
    check(local.length === 0, "fresh");
    local.setItem("marker", "original");
    document.title = "Limit-guard";
    await waitForDialog();
    local.setItem("late", "during-dialog");
    await fetch("/guard-written");
    return "late";
  } else if (stage === "route") {
    check(local.length === 1 && local.getItem(key) === "saved", "first-draft");
    await new Promise(resolve => setTimeout(resolve, 100));
    history.pushState({n:1}, "", "#one");
    history.pushState({n:2}, "", "#two");
    const changed = () => new Promise(resolve => addEventListener("popstate", resolve, {once:true}));
    const first = changed();
    history.back();
    check((await first).state.n === 1 && location.hash === "#one", "start");
    local.setItem(key, "editing");
    document.title = "Limit-route";
    await waitForDialog();
    const next = changed();
    history.forward();
    check((await next).state.n === 2 && location.hash === "#two", "stale");
    document.title = "Limit-moved";
    await fetch("/guard-written");
    // The second dialog starts and ends on exactly the same URL. A host
    // comparing only the address would mistakenly apply its old decision.
    await waitForDialog("/roundtrip-ready");
    const away = changed();
    history.back();
    check((await away).state.n === 1 && location.hash === "#one", "away");
    const again = changed();
    history.forward();
    check((await again).state.n === 2 && location.hash === "#two", "again");
    const previous = changed();
    document.title = "Limit-roundtrip";
    await fetch("/roundtrip-done");
    check((await previous).state.n === 1 && location.hash === "#one", "back");
    check(local.getItem(key) === "editing", "lost-draft");
    return "returned";
  } else if (stage === "read-route") {
    check(local.length === 1 && local.getItem(key) === "editing", "recovered-draft");
  } else if (stage === "draft") {
    check(local.length === 1 && local.getItem("marker") === "original", "base");
    local.setItem(key, "retry-me");
  } else if (["guard-read", "discard", "quit"].includes(stage)) {
    check(local.length === 3 && local.getItem("marker") === "original" &&
          local.getItem("late") === "during-dialog" && local.getItem(key) === "retry-me", "draft");
    if (stage !== "guard-read") local.setItem(key, stage);
  } else if (stage === "fill") {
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
  } else if (stage.startsWith("claim-") || stage.startsWith("winner-") || stage === "both") {
    const writer = stage.slice(stage.indexOf("-")+1);
    const other = writer === "left" ? "right" : "left";
    const claim = name => name[0].repeat(2 * 1024 * 1024 - key.length - name.length);
    if (stage === "both") {
      check(local.length === 3 && local.getItem(key) === "saved" &&
            local.getItem("left") === claim("left") &&
            local.getItem("right") === claim("right"), "recovery");
    } else {
      check(local.getItem(key) === "a".repeat(3 * 1024 * 1024), "base");
      if (stage.startsWith("claim-")) {
        // Each renderer sees the same free space before either starts writing.
        check(local.length === 1, "stale-start");
        const ready = new XMLHttpRequest();
        ready.open("GET", "/ready", false);
        ready.send();
        check(ready.status === 204, "barrier");
        local.setItem(writer, claim(writer));
        check(local.getItem(writer) === claim(writer), "local-claim");
      } else {
        check(local.length === 2 && local.getItem(writer) === claim(writer) &&
              local.getItem(other) === null, "wrong-winner");
        quota(() => local.setItem("x", ""));
        local.setItem(key, "saved");
        local.setItem(other, claim(other));
      }
    }
  } else if (stage === "idle" || stage === "idle-read") {
    if (stage === "idle") local.setItem("manual", "main-only");
    check(local.length === 3 && local.getItem(key) === "pending" &&
          local.getItem("after") === "retry" && local.getItem("manual") === "main-only", "idle-data");
    // No further mutation, reload or navigation before the native retry.
    await exchange("idle", () => openFrame("/frame-"+stage));
  } else if (stage === "verified") {
    check(local.length === 2 && local.getItem(key) === "pending" &&
          local.getItem("after") === "retry", "retry-restart");
    await exchange("verified", () => openFrame("/frame-read"));
  } else {
    check(local.length === 1 && local.getItem(key) === "saved", "previous");
    if (stage === "blocked") {
      local.setItem(key, "pending");
      check(local.getItem(key) === "pending", "cache");
      // Both origins use the same key names and share the page process.
      // Let both checkpoints fail before releasing the profile lock.
      await exchange("waiting", () => openFrame("/frame-edit"));
      document.title = "Limit-blocked";
      const response = await fetch("/continue");
      check(response.status === 204, "retry-gate");
      local.setItem("after", "retry");
      check(local.getItem(key) === "pending", "lost-edit");
      await new Promise(resolve => setTimeout(resolve, 100));
      document.title = "Limit-partial";
      const next = await fetch("/continue-frame");
      check(next.status === 204, "frame-gate");
      await exchange("retried", () => frame.contentWindow.postMessage("retry", peer));
      return "retried";
    }
    if (stage === "disk") {
      document.title = "Limit-ready";
      const response = await fetch("/continue");
      check(response.status === 204, "disk-gate");
    }
    if (stage === "large" || stage === "disk") {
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
        if self.path in ('/guard-ready', '/guard-written', '/roundtrip-ready', '/roundtrip-done'):
            self.server.waiting.set()
            if self.path == '/guard-written':
                self.server.finish.set()
            if self.path == '/roundtrip-done':
                self.server.returned.set()
            gate = self.server.roundtrip if self.path.startswith('/roundtrip-') else self.server.resume
            self.send_response(204 if gate.is_set() else 200)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        if self.path == '/ready':
            self.server.barrier.wait(timeout=15)
            self.send_response(204)
            self.end_headers()
            return
        if self.path in ('/continue', '/continue-frame'):
            gate = self.server.resume if self.path == '/continue' else self.server.finish
            self.server.waiting.set()
            self.send_response(204 if gate.wait(150) else 408)
            self.end_headers()
            return
        if self.path not in ('/fill', '/shrink', '/blocked', '/verified', '/saved', '/large',
                             '/read-large', '/frame-edit', '/frame-read', '/claim-left', '/claim-right',
                             '/winner-left', '/winner-right', '/both', '/idle', '/idle-read',
                             '/frame-idle', '/frame-idle-read', '/guard', '/draft', '/guard-read',
                             '/discard', '/quit', '/seed', '/disk', '/route', '/read-route'):
            return self.send_error(404)
        stage = self.path[1:]
        self.server.visits.append(stage)
        source = embedded if stage.startswith('frame-') else html
        body = source.replace('STAGE', stage).replace('PEERPORT', str(self.server.peer_port)).encode()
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
        server.barrier = Barrier(2)
        server.peer_port = server.server_port
        server.waiting, server.resume, server.finish = Event(), Event(), Event()
        server.roundtrip, server.returned = Event(), Event()
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
        finally:
            server.resume.set()
            server.finish.set()
            server.shutdown()
            print('Storage limit documents', server.visits, flush=True)


def guard_navigation(store, load, heading, blocked, prompt, choose, *, system_back=False):
    load('seed')
    with blocked():
        load('route', warning)
        assert store.waiting.wait(10)
        for action in ['刷新', '后退', '前进', '主页'] + (['系统返回'] if system_back else []):
            choose(prompt(action), '取消')
            heading('route', warning)
            assert not store.finish.is_set() and store.visits == ['seed', 'route']
        dialog = prompt('访问')
        store.resume.set()
        assert store.finish.wait(20), 'No history change during the navigation prompt'
        choose(dialog, '仍然访问')
        heading('moved', warning)
        dialog = prompt('刷新')
        store.roundtrip.set()
        assert store.returned.wait(20), 'The page did not return to the same history entry'
        choose(dialog, '仍然刷新')
        heading('roundtrip', warning)
        assert store.visits == ['seed', 'route']
        print('Stale reload ignored after a history round trip to the identical URL', flush=True)
        choose(prompt('后退'), '仍然后退')
        heading('returned', warning)
        choose(prompt('刷新'), '重试保存')
        heading('returned', warning+'，重试失败')
    choose(prompt('主页'), '重试保存')
    heading('returned')
    assert store.visits == ['seed', 'route']
    load('read-route')
    assert store.visits == ['seed', 'route', 'read-route']
    print('Cancelled navigation, stale decision, explicit back and retry without leaving verified', flush=True)


@contextmanager
def paired(ports=None):
    with site() as store, site() as frame:
        frame.peer_port, store.peer_port = ports or (store.server_port, frame.server_port)
        yield store, frame
        assert frame.visits == ['frame-edit', 'frame-read', 'frame-idle', 'frame-idle-read'], frame.visits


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
            count = sum(line.endswith('[mmb] Warning: website data not saved') for line in lines)
            assert count <= 1 and (failed is None or count == int(failed)), lines
            return count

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

        # The filesystem has ample space again. Only the per-origin quota
        # prevents both independent edits from reaching the same file.
        with ThreadPoolExecutor(max_workers=2) as pool:
            writers = {key: pool.submit(load, 'claim-'+key, failed=None) for key in ('left', 'right')}
            warnings = {key: task.result() for key, task in writers.items()}
        assert sorted(warnings.values()) == [0, 1], warnings
        assert path.stat().st_size == 10*1024**2+24 and set(directory.iterdir()) == names
        winner, = (key for key, count in warnings.items() if not count)
        load('winner-'+winner)
        load('both')
        assert set(directory.iterdir()) == names
        print('Concurrent quota warnings', warnings, 'winner, original data and resubmission verified', flush=True)


if __name__ == '__main__':
    linux(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
