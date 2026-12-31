"""HTTP server for both native browsers' provisional navigation tests."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        state = self.server
        if self.path == '/favicon.ico':
            return self.send_error(404)
        state.paths.append(self.path)
        if self.path == '/draft':
            body = b'''<!doctype html><title>Draft-0</title>
              <style>html{background:#df4422}</style><input id="draft">
              <script>
              const field = document.querySelector('input');
              let clicks = 0;
              document.onkeydown = event => {
                if (event.key === 'F2') location.href = '/pending';
              };
              document.onclick = () => {
                if (field.value !== 'x'.repeat(clicks)) {document.title = 'Draft-lost'; return;}
                field.value += 'x';
                document.title = 'Draft-' + (++clicks);
              };
              </script>'''
        elif self.path == '/redirect':
            self.send_response(302)
            self.send_header('Location', '/pending')
            self.end_headers()
            return
        elif self.path == '/finish':
            number = state.paths.count('/finish')
            if number == 1:
                state.finishing.set()
                if not state.respond.wait(45):
                    return
            body = f'<!doctype html><title>Finish-{number}</title>'.encode()
        elif self.path == '/pending':
            index = state.paths.count('/pending') - 1
            if index < len(state.waiting):
                # No response headers or server close before Stop. Require
                # the peer to release the actual connection on its own.
                self.connection.settimeout(60)
                state.waiting[index].set()
                try:
                    if self.connection.recv(1):
                        return
                except ConnectionResetError:
                    pass
                except TimeoutError:
                    return
                state.closed[index].set()
                return
            body = f'<!doctype html><title>Resumed-{index}</title>'.encode()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def site(count):
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        server.paths = []
        server.waiting = [Event() for _ in range(count)]
        server.closed = [Event() for _ in server.waiting]
        server.finishing, server.respond = Event(), Event()
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
        finally:
            server.respond.set()
            print('Stop navigation paths', server.paths, 'closed', [e.is_set() for e in server.closed], flush=True)
            server.shutdown()
