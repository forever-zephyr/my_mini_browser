"""Use the same frame origin under distinct top-level sites on all three hosts."""
from contextlib import contextmanager, ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import ssl
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from threading import Thread


html = r'''<!doctype html><meta charset=utf-8><body><script>
const test = CASE;
function check(store, key, before, write) {
  if (store.getItem(key) !== before)
    throw Error(key+"-expected-"+before+"-got-"+store.getItem(key));
  if (write) {
    store.setItem(key, write);
    if (store.getItem(key) !== write) throw Error(key+"-write");
  }
}
function report(result) {
  if (test.parent) parent.postMessage(result, test.parent);
  else if (result === "removed") document.title = "Part-removed";
  else document.title = result === "ok" ? test.title : "Part-error-"+result;
}
try {
  if (test.keep) check(localStorage, "unrelated", test.keep === "seed" ? null : "safe",
                       test.keep === "seed" ? "safe" : null);
  if (test.child) {
    const frame = document.createElement("iframe");
    frame.src = test.child;
    addEventListener("message", event => {
      if (event.source === frame.contentWindow && event.origin === new URL(test.child).origin)
        report(event.data);
    });
    document.body.appendChild(frame);
  } else {
    check(localStorage, "disk", test.disk, test.write);
    check(sessionStorage, "tab", test.tab, test.write);
    if (test.watch) {
      sessionStorage.setItem("tab", "retained");
      addEventListener("storage", event => {
        const ok = event.key === null && event.storageArea === localStorage &&
          event.url === location.origin+"/" && !localStorage.length &&
          sessionStorage.getItem("tab") === "retained";
        report(ok ? "removed" : "clear-event");
      });
    }
    setTimeout(() => report("ok"), 80);
  }
} catch (e) { report(e.message); }
</script>'''


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        scheme = "https" if isinstance(self.connection, ssl.SSLSocket) else "http"
        url = scheme + "://" + self.headers["Host"] + self.path
        case = self.server.pages.get(url)
        if case is None:
            return self.send_error(404)
        self.server.visits.append(url)
        body = html.replace("CASE", json.dumps(case)).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def scenario(*, reverse=None, cli=False):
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
            # The disposable emulator routes 10.0.2.2 to the runner's loopback.
            other = f"http://10.0.2.2:{port}"
            reverse("reverse", "tcp:8767", f"tcp:{port}")
            reverse("reverse", "tcp:8766", f"tcp:{alt}")
            port, alt = 8767, 8766
        else:
            other = f"http://127.0.0.2:{listen('127.0.0.2')}"
        target = f"http://127.0.0.1:{port}"
        kept = f"http://localhost:{port}"
        same = f"http://127.0.0.1:{alt}"
        moved = f"http://localhost:{alt}"
        rounds = []
        for phase in ("seed", "restart", "clear"):
            steps = []
            rounds.append(steps)
            seen = set()
            # Leaf is always the same origin. An intervening foreign ancestor
            # must also distinguish A -> B -> A from a directly visited A.
            for label, chain, key in (
                    ("direct", [target], "first"),
                    ("port", [same, target], "first"),
                    ("embed", [kept, target], "second"),
                    ("other", [other, target], "third"),
                    ("nested", [target, kept, target], "nested"),
                    ("return", [target], "first"),
                    ("moved", [moved, target], "second")):
                title = f"Part-{phase}-{label}"
                urls = [f"{origin}/{phase}-{label}-{i}" for i, origin in enumerate(chain)]
                steps.append((urls[0], title))
                for i, url in enumerate(urls):
                    case = pages[url] = {"title": title}
                    if i:
                        case["parent"] = chain[i-1]
                    if i+1 < len(chain):
                        case["child"] = urls[i+1]
                        if label == "embed":
                            case["keep"] = phase
                    else:
                        writing = phase == "seed" and key not in seen
                        case.update(disk=None if writing or phase == "clear" else key,
                                    tab=key if phase == "seed" and key in seen and not cli else None,
                                    write=key if writing else None,
                                    watch=not cli and phase == "restart" and label == "moved")
                        seen.add(key)
        try:
            yield target, kept, rounds
            assert visits == list(pages), visits
        finally:
            print("Partition documents", len(visits), "of", len(pages), visits[-4:], flush=True)


def linux(exe):
    with TemporaryDirectory() as folder, scenario(cli=True) as (target, kept, rounds):
        config = Path(folder)/"settings.mmb"
        def invoke(*args):
            return run([exe, "--config", str(config), *args], cwd=folder,
                       check=True, text=True, stdout=-1, timeout=25).stdout.strip()

        for index, steps in enumerate(rounds):
            if index == 2:
                usage = dict(line.split("\t") for line in invoke("--site-data").splitlines())
                assert set(usage) == {target, kept}, usage
                assert len(list((config.parent/"LocalStorage").glob("*.localsto"))) == 5
                invoke("--clear-site-data", target)
                assert invoke("--site-data") == kept+"\t"+usage[kept]
            for url, expected in steps:
                title = invoke("--title", "--timeout", "15", "--require-landlock", "--wait-ms", "900", url)
                print("Linux partition", url, title, flush=True)
                assert title == expected, (title, expected)


def schemeful_sites(exe):
    """Run inside linux_dns.py's private network with two real top-level schemes."""
    with TemporaryDirectory() as folder, ExitStack() as stack:
        cert, key = Path(folder)/"ca.pem", Path(folder)/"key.pem"
        run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-keyout", key,
             "-out", cert, "-days", "1", "-subj", "/CN=mmb.test",
             "-addext", "subjectAltName=DNS:mmb.test,DNS:page.mmb.test,IP:127.0.0.1"],
            check=True, stderr=-1)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        pages, visits = {}, []
        def listen(tls):
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
            server.pages, server.visits = pages, visits
            if tls:
                server.socket = context.wrap_socket(server.socket, server_side=True)
            Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
            return server.server_port

        plain, secure = listen(False), listen(True)
        frame = f"https://127.0.0.1:{secure}"
        seen = set()
        for index, (top, value) in enumerate((
                (frame, "standalone"),
                (f"http://127.0.0.1:{plain}", "plain-ip"),
                (f"http://mmb.test:{plain}", "plain-domain"),
                (f"https://mmb.test:{secure}", "secure-domain"),
                (f"http://page.mmb.test:{plain}", "plain-domain"),
                (f"https://page.mmb.test:{secure}", "secure-domain"),
                (f"http://127.0.0.1:{plain}", "plain-ip"),
                (frame, "standalone"))):
            title = "Part-"+value
            url, leaf = f"{top}/top-{index}", f"{frame}/leaf-{index}"
            case = dict(disk=value if value in seen else None, tab=None,
                        write=None if value in seen else value, title=title)
            if top == frame:
                pages[url] = case
            else:
                pages[url] = dict(child=leaf, title=title)
                pages[leaf] = dict(case, parent=top)
            actual = run([exe, "--config", Path(folder)/"profile"/"settings.mmb", "--title",
                          "--require-landlock", "--allow-ip", "127.0.0.1", "--wait-ms", "900",
                          "--timeout", "15", url], env=dict(HOME=folder, LANG="C.UTF-8", MMB_CA_FILE=str(cert)),
                         cwd=folder, check=True, text=True, stdout=-1, timeout=25).stdout.strip()
            print("Schemeful site", top, actual, flush=True)
            assert actual == title and visits == list(pages), (actual, title, visits)
            seen.add(value)


if __name__ == "__main__":
    linux(str(Path(sys.argv[1]).resolve()))
