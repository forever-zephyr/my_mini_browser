"""Synchronize more live embedded storage areas than the old 32-entry queue could hold."""
from collections import Counter
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread


COUNT = 40
LIVE_LIMIT = 64
OVERFLOW_COUNT = LIVE_LIMIT + 8

top = r"""<!doctype html><meta charset=utf-8><body><script>
const origins = ORIGINS, role = location.pathname.slice(1);
const frames = [], ready = new Set(), done = new Set(), saved = new Set();
const waiting = Math.max(0, origins.length - LIMIT);
function write(first, end) {
  for (let i = first; i < end; ++i) frames[i].contentWindow.postMessage("commit", origins[i]);
}
let failed = false;
function report(state) {
  if (failed) return;
  if (state.startsWith("error")) failed = true;
  document.title = "Burst-"+role+"-"+state;
}
addEventListener("message", e => {
  const i = origins.indexOf(e.origin);
  if (i < 0 || !frames[i] || e.source !== frames[i].contentWindow) return;
  if (e.data === "ready") {
    if (ready.has(i)) return report("error-reload-"+i);
    ready.add(i);
    report("ready-"+ready.size);
    // Register the same first 64 origins in both renderers, regardless of
    // HTTP completion order. Commit the waiting writers' notes first.
    if (ready.size === LIMIT) mount(origins.length);
    if ((role === "writer" || role === "seed") && ready.size === origins.length)
      write(waiting ? LIMIT : 0, origins.length);
  } else if (e.data === "saved") {
    if (role !== "writer" || i < LIMIT || saved.has(i)) return report("error-save-"+i);
    saved.add(i);
    if (saved.size === waiting) write(0, LIMIT);
  } else if (e.data === "done") {
    if (done.has(i)) return report("error-duplicate-"+i);
    done.add(i);
    report("done-"+done.size);
    // Neither page releases a slot until every initial component on that
    // page has responded. Keep the waiting frames and both top documents.
    if (waiting && role !== "reopen" && done.size === LIMIT) {
      for (let j = 0; j < LIMIT; ++j)
        if (!done.has(j)) return report("error-early-"+j);
      frames.slice(0, waiting).forEach(frame => frame.remove());
    }
  } else report("error-"+i+"-"+e.data);
});
function mount(end) {
  while (frames.length < end) {
    const frame = document.createElement("iframe");
    frame.src = origins[frames.length] + "/" + role;
    frames.push(frame);
    document.body.appendChild(frame);
  }
}
mount(role === "reopen" ? origins.length : Math.min(LIMIT, origins.length));
</script>"""

# Keep the same top document and 61 of its readers alive. The remaining
# three readers first request storage while every subscription is occupied.
rotating_reader = r"""<!doctype html><meta charset=utf-8><body><script>
const origins = ORIGINS, readers = origins.slice(0, LIMIT), done = new Set();
let failed = false;
function fail(reason) {
  if (!failed) document.title = "Burst-reader-error-"+reason;
  failed = true;
}
function attach(origin, role) {
  return new Promise(resolve => {
    const frame = document.createElement("iframe");
    let ready = false;
    function relay(e) {
      if (e.source !== frame.contentWindow || e.origin !== origin) return;
      const id = origins.indexOf(origin);
      if (e.data === "ready" && !ready) {
        ready = true;
        resolve(() => { removeEventListener("message", relay); frame.remove(); });
      } else if (ready && role === "reader" && e.data === "done" && !done.has(id)) {
        done.add(id);
        if (!failed) document.title = "Burst-reader-done-"+done.size;
      } else fail(id+"-"+e.data);
    }
    addEventListener("message", relay);
    frame.src = origin+"/"+role;
    document.body.appendChild(frame);
  });
}
async function rotate() {
  const fill = await Promise.all(origins.slice(LIMIT, LIMIT+3).map(o => attach(o, "spare")));
  await Promise.all(readers.slice(0, -3).map(o => attach(o, "reader")));
  // Cancel a waiting frame before it can consume a newly released slot.
  const cancel = await attach(origins[LIMIT+3], "spare");
  await Promise.all(readers.slice(-3, -1).map(o => attach(o, "reader")));
  const duplicate = await attach(readers.at(-1), "spare");
  cancel();
  fill.forEach(remove => remove());
  // Losing this older document must not cancel the new one sharing its area.
  await attach(readers.at(-1), "reader");
  duplicate();
  if (!failed) document.title = "Burst-reader-ready-"+readers.length;
}
rotate().catch(e => fail(e.name));
</script>"""

child = r"""<!doctype html><meta charset=utf-8><script>
const home = HOME, id = INDEX, role = location.pathname.slice(1);
const note = "note-"+id, ack = "seen-"+id;
function send(state) { parent.postMessage(state, home); }
function run() {
  const local = localStorage, session = sessionStorage;
  if (session.length) return send("session");
  if (role === "reopen")
    return send(local.length === 2 && local.note === note && local.ack === ack ? "done" : "readback");
  if (local.length) return send("initial");
  if (role === "warm" || role === "prime" || role === "spare") return send("ready");
  session.role = role;
  const writer = role === "writer" || role === "seed";
  let seen = false;
  addEventListener("storage", e => {
    if (seen || e.storageArea !== local || session.role !== role) return send("unexpected");
    seen = true;
    const source = location.origin + (role === "recover" ? "/" : writer ? "/reader" : "/writer");
    if (e.url !== source || e.oldValue !== null) return send("source");
    if (e.key !== (writer ? "ack" : "note") || e.newValue !== (writer ? ack : note))
      return send("event");
    if (local.note !== note || (writer && local.ack !== ack)) return send("cache");
    if (!writer) local.ack = ack;
    send("done");
  });
  if (writer) addEventListener("message", e => {
    if (e.source !== parent || e.origin !== home || e.data !== "commit") return;
    local.note = note;
    if (role === "seed") send("done");
    else if (id >= LIMIT) setTimeout(() => send("saved"), 0);
  });
  send("ready");
}
try { run(); } catch (e) { send(e.name); }
</script>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path not in self.server.paths:
            return self.send_error(404)
        self.server.visits.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        body = self.server.rotation if self.path == "/reader" and self.server.rotation else self.server.body
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def scenario(reverse=None, *, overrun=False, count=COUNT, prime=False, revisit=False, rotate=False):
    assert not overrun or count == COUNT
    assert not rotate or count == LIVE_LIMIT
    assert sum((overrun, prime, revisit, rotate)) <= 1
    with ExitStack() as stack:
        servers = []
        for index in range(count+1 + (4 if rotate else 0)):
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
            server.visits = []
            server.rotation = None
            server.paths = ["/seed", "/recover", "/reopen"] if overrun else ["/reader", "/writer", "/reopen"]
            if prime:
                server.paths = ["/prime"]
            if revisit:
                server.paths.insert(0, "/warm")
            if rotate and index >= count:
                server.paths = ["/spare"] + (server.paths if index == count else [])
            servers.append(server)
        root = servers[0]
        home = f"http://localhost:{root.server_port}"
        host = "127.0.0.1"
        if reverse:
            port = 8769 if rotate else 8768 if count > LIVE_LIMIT else 8767
            reverse("reverse", f"tcp:{port}", f"tcp:{root.server_port}")
            home, host = f"http://localhost:{port}", "10.0.2.2"
        origins = [f"http://{host}:{server.server_port}" for server in servers[1:]]
        root.body = top.replace("ORIGINS", json.dumps(origins[:count])).replace("LIMIT", str(LIVE_LIMIT)).encode()
        if rotate:
            root.rotation = rotating_reader.replace("ORIGINS", json.dumps(origins)).replace("LIMIT", str(LIVE_LIMIT)).encode()
        for i, server in enumerate(servers[1:]):
            server.body = (child.replace("HOME", json.dumps(home)).replace("INDEX", str(i))
                           .replace("LIMIT", str(LIVE_LIMIT)).encode())
        for server in servers:
            Thread(target=server.serve_forever, args=(.05,), daemon=True).start()
            stack.callback(server.shutdown)
        try:
            yield home
            for server in servers:
                assert server.visits == server.paths, server.visits
        finally:
            visits = Counter(path for server in servers for path in server.visits)
            print("Embedded burst documents", dict(visits), flush=True)
