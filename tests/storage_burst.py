"""Synchronize more live embedded storage areas than the old 32-entry queue could hold."""
from collections import Counter
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread


COUNT = 40

top = r"""<!doctype html><meta charset=utf-8><body><script>
const origins = ORIGINS, role = location.pathname.slice(1);
const frames = [], ready = new Set(), done = new Set();
let failed = false;
function report(state) {
  if (failed) return;
  if (state.startsWith("error")) failed = true;
  document.title = "Burst-"+role+"-"+state;
}
addEventListener("message", e => {
  const i = origins.indexOf(e.origin);
  if (i < 0 || e.source !== frames[i].contentWindow) return;
  if (e.data === "ready") {
    if (ready.has(i)) return report("error-reload-"+i);
    ready.add(i);
    report("ready-"+ready.size);
    if ((role === "writer" || role === "seed") && ready.size === origins.length)
      frames.forEach((frame, j) => frame.contentWindow.postMessage("commit", origins[j]));
  } else if (e.data === "done") {
    if (done.has(i)) return report("error-duplicate-"+i);
    done.add(i);
    report("done-"+done.size);
  } else report("error-"+i+"-"+e.data);
});
for (const origin of origins) {
  const frame = document.createElement("iframe");
  frame.src = origin + "/" + role;
  frames.push(frame);
  document.body.appendChild(frame);
}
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
        self.send_header("Content-Length", str(len(self.server.body)))
        self.end_headers()
        self.wfile.write(self.server.body)


@contextmanager
def scenario(reverse=None, *, overrun=False):
    with ExitStack() as stack:
        servers = []
        for _ in range(COUNT+1):
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
            server.visits = []
            server.paths = ["/seed", "/recover", "/reopen"] if overrun else ["/reader", "/writer", "/reopen"]
            servers.append(server)
        root = servers[0]
        home = f"http://localhost:{root.server_port}"
        host = "127.0.0.1"
        if reverse:
            reverse("reverse", "tcp:8767", f"tcp:{root.server_port}")
            home, host = "http://localhost:8767", "10.0.2.2"
        origins = [f"http://{host}:{server.server_port}" for server in servers[1:]]
        root.body = top.replace("ORIGINS", json.dumps(origins)).encode()
        for i, server in enumerate(servers[1:]):
            server.body = child.replace("HOME", json.dumps(home)).replace("INDEX", str(i)).encode()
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
