"""Check live localStorage delivery between real pages in the same partition."""
from contextlib import contextmanager, ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread


page = r'''<!doctype html><meta charset=utf-8><body><script>
const test = CASE;
const role = test.role;
let broken = false;
function report(state) {
  if (broken) return;
  if (state.startsWith("error")) broken = true;
  if (test.parent) parent.postMessage(state, test.parent);
  else document.title = "Embed-"+state+"-"+role;
}
function check(ok, step) { if (!ok) throw Error(step); }
function run() {
  const local = localStorage, session = sessionStorage;
  const isolated = role === "other" || role === "direct";
  const saved = isolated ? role : "saved";
  check(!session.length, "session");
  if (test.restart) {
    check(local.length === 1 && local.getItem("note") === saved, "restart");
    report("read");
    return;
  }
  check(!local.length, "initial");
  session.setItem("owner", role);
  const writer = role === "writer";
  const source = location.origin + (writer ? "/frame-reader" : "/frame-writer");
  // Every next write depends on receiving and checking the preceding event.
  const expected = writer ?
    [["note","draft","edited"],["note",null,"clear-me"],["note",null,"saved"]] :
    [["note",null,"draft"],["note","edited",null],[null,null,null]];
  let count = 0;
  addEventListener("storage", event => {
    try {
      check(!isolated, "unrelated-event");
      check(event.url === source && event.storageArea === local, "source");
      check(session.getItem("owner") === role, "owner");
      check(count < expected.length, "extra");
      const [key, old, value] = expected[count++];
      check(event.key === key && event.oldValue === old && event.newValue === value, "values-"+count);
      check(local.getItem("note") === value && local.length === Number(value !== null), "cache-"+count);
      if (writer) {
        if (count === 1) local.removeItem("note");
        if (count === 2) local.clear();
      } else {
        local.setItem("note", ["edited","clear-me","saved"][count-1]);
      }
      report(count === 3 ? "done" : "step"+count);
    } catch (e) { report("error-"+e.message); }
  });
  if (isolated || writer) local.setItem("note", isolated ? role : "draft");
  report("ready");
}
if (test.child) {
  const frame = document.createElement("iframe");
  frame.src = test.child;
  addEventListener("message", event => {
    if (event.source === frame.contentWindow && event.origin === new URL(test.child).origin)
      report(event.data);
  });
  document.body.appendChild(frame);
} else {
  try { run(); } catch (e) { report("error-"+e.message); }
}
</script>'''


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = "http://" + self.headers["Host"] + self.path
        case = self.server.pages.get(url)
        if case is None:
            return self.send_error(404)
        self.server.visits.append(url)
        body = page.replace("CASE", json.dumps(case)).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def scenario(reverse=None):
    pages, visits = {}, []
    with ExitStack() as stack:
        def listen(ip="127.0.0.1"):
            server = stack.enter_context(ThreadingHTTPServer((ip, 0), Handler))
            server.pages, server.visits = pages, visits
            Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
            return server.server_port

        port, alt = listen(), listen()
        if reverse:
            other = f"http://10.0.2.2:{port}"
            reverse("reverse", "tcp:8767", f"tcp:{port}")
            reverse("reverse", "tcp:8766", f"tcp:{alt}")
            port, alt = 8767, 8766
        else:
            other = f"http://127.0.0.2:{listen('127.0.0.2')}"
        target = f"http://127.0.0.1:{port}"
        tops = dict(reader=f"http://localhost:{port}", direct=target, other=other,
                    writer=f"http://localhost:{alt}")
        initial, reopened = {}, {}
        for restart, group in ((False, initial), (True, reopened)):
            for role, top in tops.items():
                path = ("read-" if restart else "") + role
                url = group[role] = top+"/"+path
                case = dict(role=role, restart=restart)
                if top == target:
                    pages[url] = case
                else:
                    leaf = target+"/frame-"+path
                    pages[url] = dict(case, child=leaf)
                    pages[leaf] = dict(case, parent=top)
        try:
            yield initial, reopened
            assert visits == list(pages), visits
        finally:
            print("Embedded storage documents", len(visits), "of", len(pages), visits[-3:], flush=True)
