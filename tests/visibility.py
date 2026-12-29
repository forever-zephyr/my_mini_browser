"""One live document, two foreground transitions, no page reloads."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from queue import Queue
from threading import Thread
from time import sleep


document = b'''<!doctype html><meta charset=utf-8>
<style>html,body{margin:0;height:100%;background:#df4422}</style>
<script>
let frames = 0, hiddenAt, resumed = 0;
function tick() {
  ++frames;
  if (frames === 3 && !document.hidden && document.visibilityState === "visible")
    document.title = "Foreground-0";
  requestAnimationFrame(tick);
}
requestAnimationFrame(tick);
document.addEventListener("visibilitychange", () => {
  const state = document.visibilityState;
  if (document.hidden !== (state === "hidden")) throw new Error("visibility mismatch");
  if (document.hidden) hiddenAt = frames;
  fetch("/" + state + "/" + frames);
  if (!document.hidden && hiddenAt !== undefined) {
    const id = ++resumed;
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (!document.hidden) document.title = "Foreground-" + id;
    }));
  }
});
</script>'''


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/page':
            self.server.loads += 1
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(document)))
            self.end_headers()
            self.wfile.write(document)
            return
        fields = self.path.strip('/').split('/')
        if len(fields) != 2 or fields[0] not in ('hidden', 'visible') or not fields[1].isdigit():
            return self.send_error(404)
        self.server.events.put((fields[0], int(fields[1])))
        self.send_response(204)
        self.end_headers()


@contextmanager
def site():
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        server.loads = 0
        server.events = Queue()
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
            assert server.loads == 1 and server.events.empty(), (server.loads, list(server.events.queue))
        finally:
            server.shutdown()


def transition(server, restore):
    hidden, before = server.events.get(timeout=12)
    assert hidden == 'hidden' and before >= 3, (hidden, before)
    sleep(2)
    restore()
    visible, after = server.events.get(timeout=12)
    print('Visibility events and animation frame counts:', hidden, before, visible, after, flush=True)
    # A frame in flight at the instant of switching is acceptable.
    assert visible == 'visible' and 0 <= after - before <= 1, (visible, before, after)
