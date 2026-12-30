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
        route = self.path
        if self.command == 'POST' and route in ('/save', '/cross-save'):
            display = sorted(part.strip() for header in self.headers.get_all('Cookie', [])
                             for part in header.split(';') if part.strip().startswith('order_'))
            valid &= display == ([] if route == '/cross-save' else ['order_font=serif', 'order_size=large'])
            print('Form display preferences', route, len(display), flush=True)
        order.append((self.command, route, valid))
        print('Form request', len(order), self.command, route, 'matched', valid, flush=True)
        page = ''
        status = 200
        if route in ('/compose', '/redirect', '/preserve', '/cross', '/script') and self.command == 'GET':
            destination = {'/compose': '/save', '/redirect': '/to-get', '/preserve': '/to-post',
                           '/cross': self.server.base+'/cross-save', '/script': '/receipt'}[route]
            if order.count(('GET', route, True)) == 1:
                page = f"""<form method=post action="{destination}">
                    <input name=book value="书"><input name=quantity value="2"></form>
                    <script>document.forms[0].submit()</script>"""
        elif route in ('/to-get', '/to-post') and self.command == 'POST':
            status = 303 if route == '/to-get' else 307
        elif route == '/receipt' and self.command == 'POST':
            if order.count(('POST', route, True)) == 1:
                page = '<script>addEventListener("load",()=>location.reload())</script>'
        elif route not in ('/after', '/save', '/before', '/result', '/printed', '/cross-save'):
            valid = False
        label = 'Order-' + str(len(order)) if valid else 'Order-error'
        data = ('<!doctype html><meta charset=utf-8><title>'+label+'</title>'+page).encode()
        self.send_response(status)
        if route == '/before':
            self.send_header('Set-Cookie', 'order_font=serif; SameSite=Strict; Path=/')
            self.send_header('Set-Cookie', 'order_size=large; SameSite=Lax; Path=/')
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
        base = server.base = f'http://127.0.0.1:{port}'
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
            visit(f'http://localhost:{port}/cross')
            reached(('GET', '/cross'), ('POST', '/cross-save'))
            resubmit('refresh', '/cross-save')
            visit(base+'/after')
            reached(('GET', '/after'))
            resubmit('back', '/cross-save')
            print('Cross-site form reload and history preferences verified', flush=True)
            visit(base+'/script')
            choose(False)
            reached(('GET', '/script'), ('POST', '/receipt'))
            resubmit('refresh', '/receipt')
            print('Scripted form reload cancelled and toolbar retry verified', flush=True)
        finally:
            server.shutdown()
            print('Form history documents', server.order, flush=True)


if __name__ == '__main__':
    import os
    from pathlib import Path
    import subprocess
    import sys
    from tempfile import TemporaryDirectory

    binary = Path(sys.argv[1]).resolve()
    with ThreadingHTTPServer(('127.0.0.1', 0), Form) as server, TemporaryDirectory() as work:
        server.base = f'http://127.0.0.1:{server.server_port}'
        server.order = []
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            command = [binary, '--config', Path(work)/'settings.mmb', '--title',
                       '--require-landlock', '--allow-ip', '127.0.0.1',
                       '--timeout', '18', '--wait-ms', '1800', server.base+'/script']
            env = dict(os.environ, HOME=work, LANG='C.UTF-8')
            result = subprocess.run(command, cwd=work, env=env,
                                    text=True, capture_output=True, timeout=25)
            print('CLI form', result.returncode, result.stdout, result.stderr, server.order, flush=True)
            if 'Page worker terminated by signal' in result.stderr and Path('linux-symbols.txt').exists():
                from realtime import diagnose_linux
                server.order = []
                diagnose_linux(command, work, env)
                raise AssertionError('Original form worker crashed')
            assert result.returncode == 0 and result.stdout.strip() == 'Order-2'
            assert server.order == [('GET', '/script', True), ('POST', '/receipt', True)]
            assert 'Form resubmission skipped in non-interactive mode' in result.stderr
        finally:
            server.shutdown()
