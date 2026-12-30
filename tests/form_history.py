"""Use a disposable order form to observe the browser's actual navigation methods."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from time import monotonic, sleep


class Form(BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        valid = body == (b'book=%E4%B9%A6&quantity=2' if self.command == 'POST' else b'')
        if self.command == 'POST':
            valid &= self.headers.get_content_type() == 'application/x-www-form-urlencoded'
        order = self.server.order
        order.append((self.command, self.path, valid))
        print('Form request', len(order), self.command, self.path, 'correct body and type', valid, flush=True)
        route = self.path
        page = ''
        status = 200
        if route in ('/compose', '/redirect', '/preserve') and self.command == 'GET':
            destination = {'/compose': '/save', '/redirect': '/to-get', '/preserve': '/to-post'}[route]
            if order.count(('GET', route, True)) == 1:
                page = f"""<form method=post action="{destination}">
                    <input name=book value="书"><input name=quantity value="2"></form>
                    <script>document.forms[0].submit()</script>"""
        elif route in ('/to-get', '/to-post') and self.command == 'POST':
            status = 303 if route == '/to-get' else 307
        elif route not in ('/after', '/save', '/before', '/result', '/printed'):
            valid = False
        label = 'Order-' + str(len(order)) if valid else 'Order-error'
        data = ('<!doctype html><meta charset=utf-8><title>'+label+'</title>'+page).encode()
        self.send_response(status)
        if status != 200:
            self.send_header('Location', '/result' if status == 303 else '/printed')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_GET


def exercise(visit, action, choose, check, reverse=None):
    with ThreadingHTTPServer(('127.0.0.1', 0), Form) as server:
        port = server.server_port
        if reverse:
            reverse('reverse', 'tcp:8767', f'tcp:{port}')
            port = 8767
        base = f'http://127.0.0.1:{port}'
        server.order = []
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            expected = []

            def reached(*requests):
                for method, path in requests:
                    expected.append((method, path, True))
                check('Order-'+str(len(expected)), base+expected[-1][1])
                assert server.order == expected, (server.order, expected)

            def resubmit(button, path):
                for accept in (False, True):
                    action(button)
                    choose(accept)
                    reached(*([('POST', path)] if accept else []))
                    print('Form decision', button, accept, len(server.order), flush=True)

            visit(base+'/before')
            reached(('GET', '/before'))
            visit(base+'/compose')
            reached(('GET', '/compose'), ('POST', '/save'))
            resubmit('refresh', '/save')
            visit(base+'/after')
            reached(('GET', '/after'))
            resubmit('back', '/save')
            action('back')
            # Blink may replace the form entry when it submits before load.
            deadline = monotonic()+15
            while len(server.order) == len(expected) and monotonic() < deadline:
                sleep(.05)
            previous = server.order[-1][1]
            assert previous in ('/before', '/compose'), server.order
            reached(('GET', previous))
            resubmit('forward', '/save')
            visit(base+'/redirect')
            reached(('GET', '/redirect'), ('POST', '/to-get'), ('GET', '/result'))
            action('refresh')
            reached(('GET', '/result'))
            visit(base+'/preserve')
            reached(('GET', '/preserve'), ('POST', '/to-post'), ('POST', '/printed'))
            resubmit('refresh', '/printed')
            visit(base+'/save')
            reached(('GET', '/save'))
            action('refresh')
            reached(('GET', '/save'))
            print('Form history, cancellation, exact body, 303, 307 and fresh GET verified', flush=True)
        finally:
            server.shutdown()
            print('Form history documents', server.order, flush=True)
