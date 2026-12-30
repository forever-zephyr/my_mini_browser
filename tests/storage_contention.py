"""Race real GUI tabs for the same localStorage quota, then free space."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Barrier, Event, Thread


page = r'''<!doctype html><meta charset=utf-8><script>
const role = location.pathname.slice(1);
const local = localStorage;
const pad = "a".repeat(5 * 1024 * 1024 - "pad".length - "reserve".length - 6);
const values = {left:"LL", right:"R"}; // Each key and value uses six UTF-16 units.
const peer = role === "left" ? "right" : "left";
function check(ok, reason) { if (!ok) throw Error(reason); }
function show(state) { document.title = state+"-"+role; }
function fail(e) { document.title = "Race-error-"+role+"-"+e.message; }
async function gate(name) {
  // Opening and inspecting three emulator tabs can exceed a single
  // network request's timeout. The server keeps the gate across polls.
  for (let attempt = 0; attempt < 50; ++attempt) {
    const response = await fetch("/"+name+"-"+role, {cache:"no-store"});
    if (response.status !== 202) return response.status;
  }
  throw Error(name+"-timeout");
}
function both() {
  return local.length === 3 && local.getItem("reserve") === null &&
         local.getItem("left") === values.left && local.getItem("right") === values.right;
}
async function run() {
  if (role === "left") {
    check(local.length === 0, "not-empty");
    local.setItem("pad", pad);
    local.setItem("reserve", "");
  }
  check(local.getItem("pad") === pad, "original");
  if (role === "restart") {
    check(both(), "restart");
    local.setItem("x", ""); // Only one UTF-16 unit remains after recovery.
    try { local.setItem("y", ""); } catch (e) {
      check(e.name === "QuotaExceededError", "quota");
      show("Verified");
      return;
    }
    throw Error("missing-limit");
  }
  check(local.getItem("reserve") === "", "reserve");
  if (role === "inspect") {
    const saved = local.getItem("left") === values.left ? "left" : "right";
    check(local.length === 3 && local.getItem(saved) === values[saved], "committed");
    try { local.setItem("x", ""); } catch (e) {
      check(e.name === "QuotaExceededError", "full");
      document.title = "Saved-"+saved;
      return;
    }
    throw Error("not-full");
  }
  check(local.length === 2, "prior-claim");
  sessionStorage.setItem("owner", role);
  show("Armed");
  // No synchronous request while the user is still opening a second tab.
  check(await gate("join") === 204, "join");
  const barrier = new XMLHttpRequest();
  barrier.open("GET", "/ready", false);
  barrier.send();
  check(barrier.status === 204, "barrier");
  local.setItem(role, values[role]);
  check(local.getItem(role) === values[role], "cache");
  show("Claim");
  let invalid = false;
  addEventListener("storage", event => {
    try {
      check(event.storageArea === local && event.url === location.origin+"/"+peer, "source");
      check(sessionStorage.getItem("owner") === role, "session");
      if (!invalid && both()) show("Merged");
    } catch (e) { invalid = true; fail(e); }
  });
  // Only the already saved tab frees space. The other tab never writes
  // again, so recovery requires the original pending edit to survive.
  const status = await gate("release");
  check(status === 200 || status === 204, "release");
  if (status === 204) local.removeItem("reserve");
}
run().catch(fail);
</script>'''


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        server = self.server
        if self.path in ('/join-left', '/join-right'):
            side = self.path.split('-')[1]
            server.join[side].set()
            peer = 'right' if side == 'left' else 'left'
            self.send_response(204 if server.join[peer].wait(4) else 202)
        elif self.path == '/ready':
            server.ready.wait(timeout=20)
            self.send_response(204)
        elif self.path in ('/release-left', '/release-right'):
            side = self.path.split('-')[1]
            server.claims[side].set()
            released = server.release.wait(4)
            self.send_response((204 if server.winner == side else 200) if released else 202)
        elif self.path in ('/left', '/right', '/inspect', '/restart'):
            server.visits.append(self.path)
            body = page.encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)
            return
        else:
            self.send_error(404)
            return
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', '0')
        self.end_headers()


@contextmanager
def site():
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        server.join = {key: Event() for key in ('left', 'right')}
        server.ready = Barrier(2)
        server.winner, server.release = None, Event()
        server.claims = {key: Event() for key in ('left', 'right')}
        server.visits = []
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
            assert server.visits == ['/left', '/right', '/inspect', '/restart'], server.visits
        finally:
            for event in server.join.values():
                event.set()
            server.ready.abort()
            server.release.set()
            server.shutdown()
            print('Quota race documents', server.visits, flush=True)
