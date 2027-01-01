"""Observe a form receipt reloaded by an iframe while its parent stays open."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Empty, Queue
from tempfile import TemporaryDirectory
from threading import Event, Thread
import os
import subprocess
import sys


parent = """<!doctype html><title>Orders</title><script>
let started = false;
addEventListener('message', event => {
  const box = document.querySelector('iframe');
  if (!box || event.source !== box.contentWindow || event.origin !== 'CHILD') return;
  document.title = event.data;
  if (!started) {
    started = true;
    next();
  }
});
async function next() {
  const response = await fetch('/next', {cache:'no-store'});
  const command = await response.text();
  const box = document.querySelector('iframe');
  if (command === 'remove') {
    box.remove();
    document.title = 'Order-removed';
    await fetch('/removed');
    return;
  }
  if (command) box.contentWindow.postMessage(command, 'CHILD');
  setTimeout(next, 200);
}
</script><iframe src="CHILD/editor"></iframe>"""

editor = """<!doctype html><meta charset=utf-8><form method=post action="/receipt">
<input name=book value="书"><input name=quantity value="2"></form>
<script>document.forms[0].submit()</script>"""

receipt = """<!doctype html><script>
addEventListener('message', event => {
  if (event.source !== parent || event.origin !== 'PARENT') return;
  if (event.data === 'reload') location.reload();
  if (event.data === 'check') parent.postMessage('Order-live-NUMBER', 'PARENT');
});
addEventListener('load', () => parent.postMessage('Order-receipt-NUMBER', 'PARENT'));
</script>"""


class Orders(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        state = self.server
        if self.path == '/next' and self.command == 'GET':
            try:
                page = state.commands.get_nowait()
                print('Parent command', page, flush=True)
            except Empty:
                page = ''
        elif self.path == '/removed' and self.command == 'GET':
            state.removed.set()
            page = ''
        else:
            body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
            valid = (self.command == 'POST' and self.path == '/receipt' and
                     self.headers.get_content_type() == 'application/x-www-form-urlencoded' and
                     body == b'book=%E4%B9%A6&quantity=2')
            if self.path in ('/orders', '/editor'):
                valid = self.command == 'GET' and not body
            state.requests.append((self.command, self.path, valid))
            print('Frame document', state.requests[-1], flush=True)
            if not valid:
                page = "<script>parent.postMessage('Order-error','*')</script>"
            elif self.path == '/orders':
                page = parent.replace('CHILD', state.child)
            elif self.path == '/editor':
                page = editor
            else:
                number = state.requests.count(('POST', '/receipt', True))
                page = receipt.replace('PARENT', state.origin).replace('NUMBER', str(number))
        data = page.encode()
        self.send_response(200)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_GET


@contextmanager
def site(cross, reverse=None):
    with ThreadingHTTPServer(('127.0.0.1', 0), Orders) as server:
        port = server.server_port
        if reverse:
            reverse('reverse', 'tcp:8767', f'tcp:{port}')
            port = 8767
        server.child = f'http://127.0.0.1:{port}'
        server.origin = f'http://localhost:{port}' if cross else server.child
        server.requests, server.commands, server.removed = [], Queue(), Event()
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server, server.origin+'/orders'
        finally:
            server.shutdown()
            print('Embedded form documents', 'cross-site' if cross else 'same-site', server.requests, flush=True)


def expected(count):
    return [('GET', '/orders', True), ('GET', '/editor', True)] + [('POST', '/receipt', True)]*count


def exercise(visit, action, choose, check, reverse=None):
    for cross in (False, True):
        with site(cross, reverse) as (server, url):
            visit(url)
            check('Order-receipt-1', url)
            assert server.requests == expected(1)
            server.commands.put('reload')
            choose(False)
            server.commands.put('check')
            check('Order-live-1', url)
            assert server.requests == expected(1)
            server.commands.put('reload')
            choose(True)
            check('Order-receipt-2', url)
            assert server.requests == expected(2)

            def detach():
                server.commands.put('remove')
                assert server.removed.wait(15), 'The parent did not remove its frame'

            server.commands.put('reload')
            choose(True, detach)
            check('Order-removed', url)
            assert server.requests == expected(2)
            print('Embedded form cancel, exact replay and stale answer verified', url, flush=True)


if __name__ == '__main__':
    binary = Path(sys.argv[1]).resolve()
    for cross in (False, True):
        with site(cross) as (server, url), TemporaryDirectory() as folder:
            server.commands.put('reload')
            command = [binary, '--config', Path(folder)/'profile.mmb', '--title',
                       '--require-landlock', '--allow-ip', '127.0.0.1',
                       '--timeout', '18', '--wait-ms', '2500', url]
            env = dict(os.environ, HOME=folder, LANG='C.UTF-8')
            result = subprocess.run(command, env=env, cwd=folder,
                                    text=True, capture_output=True, timeout=25)
            print('CLI embedded form', result.returncode, result.stdout, result.stderr, flush=True)
            if 'Page worker terminated by signal' in result.stderr and Path('linux-symbols.txt').exists():
                from realtime import diagnose_linux
                with site(cross) as (retry, retry_url):
                    retry.commands.put('reload')
                    diagnose_linux([*command[:-1], retry_url], folder, env)
                raise AssertionError('Original embedded form worker crashed')
            assert server.commands.empty() and server.requests == expected(1)
            assert result.returncode == 0 and result.stdout.strip() == 'Order-receipt-1'
            assert 'Form resubmission skipped in non-interactive mode' in result.stderr
