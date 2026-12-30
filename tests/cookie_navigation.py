"""Observe synthetic display settings on real top-level navigations."""
from contextlib import contextmanager, ExitStack
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import time


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        scheme = 'https' if isinstance(self.connection, ssl.SSLSocket) else 'http'
        url = f"{scheme}://{self.headers['Host']}{self.path}"
        step = self.server.plan.get(url)
        if not step:
            return self.send_error(404)
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        incoming = sorted(pair.strip() for header in self.headers.get_all('Cookie', [])
                          for pair in header.split(';') if pair.strip().startswith('nav_'))
        valid = (incoming == sorted(step['expected']) and self.command == step['method'] and
                 body == (b'view=compact' if self.command == 'POST' else b''))
        self.server.visits.append((url, valid))
        print('Navigation', self.command, self.path, 'settings', len(incoming), 'expected',
              len(step['expected']), 'matched', valid, flush=True)
        data = (step['html'] if valid else '<title>Policy-error-request</title>').encode()
        self.send_response(step['status'] if valid else 200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        if valid and step['location']:
            self.send_header('Location', step['location'])
        for change in step['changes']:
            self.send_header('Set-Cookie', change)
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_GET


@contextmanager
def scenario(reverse=None, tls=None):
    """Use two loopback hosts, or two schemes on the same DNS name."""
    with ExitStack() as stack:
        visits, plan = [], {}

        def listen(port, context=None):
            server = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', 0), Handler))
            server.plan, server.visits = plan, visits
            if context:
                server.socket = context.wrap_socket(server.socket, server_side=True)
            Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
            if reverse:
                reverse('reverse', f'tcp:{port}', f'tcp:{server.server_port}')
                return port
            return server.server_port

        port = listen(8767, tls)
        second = listen(8766, tls)
        if tls:
            site = f'https://mmb.test:{port}'
            same = f'https://page.mmb.test:{second}'
            other = f'http://mmb.test:{listen(8765)}'
        else:
            site = f'http://127.0.0.1:{port}'
            same = f'http://127.0.0.1:{second}'
            other = f'http://localhost:{port}'

        def page(url, expected, html='', method='GET', changes=(), status=200, location=None):
            assert url not in plan
            plan[url] = dict(expected=expected, html=html, method=method, changes=changes,
                             status=status, location=location)

        # Unspecified is Lax without a POST grace period. Include a script
        # write and an HTTP-only preference so each access path is checked.
        strict = ['nav_type=serif', 'nav_lines=wide', 'nav_hint=compact']
        lax = ['nav_size=large', 'nav_tint=green']
        unrestricted = ['nav_columns=two'] if tls else []
        all_rows = strict + lax + unrestricted
        visible = sorted(set(all_rows) - {'nav_hint=compact'})
        # Keep the serialized expiry identical when only SameSite changes.
        scope = '; Path=/' + ('; Secure; Domain=mmb.test' if tls else '')
        options = scope + '; Expires=' + formatdate(time()+3600, usegmt=True)
        changes = [strict[0]+'; SameSite=Strict', strict[2]+'; HttpOnly; SameSite=Strict',
                   lax[0]+'; SameSite=Lax', lax[1]]
        if tls:
            changes.append(unrestricted[0]+'; SameSite=None')
        # None without a Secure attribute is invalid even on HTTPS.
        writes = [strict[1]+'; SameSite=Strict'+options, 'nav_ignored=dom; SameSite=None; Path=/']

        def title(label, script=''):
            return f"""<!doctype html><script>
              {script}
              const seen = document.cookie.split(';').map(s=>s.trim()).filter(s=>s.startsWith('nav_')).sort();
              document.title = JSON.stringify(seen) === JSON.stringify({json.dumps(visible)})
                ? 'Policy-{label}' : 'Policy-error-dom';
            </script>"""

        page(site+'/seed', [], title('seed', f'for(const row of {json.dumps(writes)}) document.cookie=row;'),
             changes=[x+options for x in changes]+['nav_ignored=server; SameSite=None; Path=/'])
        first = [(site+'/seed', 'Policy-seed', site+'/seed')]
        steps = []

        def start(label, url, final):
            steps.append((url, 'Policy-'+label, final))

        page(other+'/away', [], '<title>Policy-away</title>')
        start('away', other+'/away', other+'/away')
        page(site+'/typed', all_rows, title('typed'))
        start('typed', site+'/typed', site+'/typed')

        def navigate(url, method):
            if method == 'POST':
                return f"""<!doctype html><form action="{url}" method=post>
                    <input name=view value=compact></form><script>document.forms[0].submit()</script>"""
            return f"""<!doctype html><a id=go href="{url}">next</a><script>document.getElementById('go').click()</script>"""

        for label, source, method, expected in [
            ('related', same, 'GET', all_rows), ('samepost', site, 'POST', all_rows),
            ('link', other, 'GET', lax+unrestricted), ('submit', other, 'POST', unrestricted),
        ]:
            entry, final = source+'/open-'+label, site+'/arrive-'+label
            page(entry, [] if source == other else all_rows, navigate(final, method))
            page(final, expected, title(label), method)
            start(label, entry, final)

        for status, method, expected in [(303, 'GET', lax+unrestricted), (307, 'POST', unrestricted)]:
            label = 'redirect'+str(status)
            entry, hop, final = other+'/form-'+label, site+'/hop-'+label, site+'/end-'+label
            page(entry, [], navigate(hop, 'POST'))
            page(hop, unrestricted, method='POST', status=status, location=final)
            page(final, expected, title(label), method)
            start(label, entry, final)

        # Even the return hop to the original host is still part of the
        # cross-site redirect chain. The committed page is first-party again.
        entry, middle, end = site+'/begin', other+'/pass', site+'/back'
        # Change only the SameSite attribute of a session setting during
        # the redirect, then delete it before the next direct navigation.
        transient = 'nav_section=books'
        once = transient+scope+'; HttpOnly; SameSite='
        page(entry, all_rows, status=302, location=middle, changes=[once+'Strict', once+'Lax'])
        page(middle, [], status=302, location=end)
        page(end, lax+unrestricted+[transient], title('bounce'),
             changes=[once+'Lax; Max-Age=0'])
        start('bounce', entry, end)
        # Swap two policies via independent write paths. The old and new
        # cross-site sets have the same size; compare actual names and values.
        def swap(label, server_mode, script_mode):
            script = json.dumps(lax[0]+options+'; SameSite='+script_mode)
            return dict(html=title(label, f'document.cookie={script};'),
                        changes=[strict[0]+options+'; SameSite='+server_mode])

        page(site+'/again', all_rows, **swap('again', 'Lax', 'Strict'))
        start('again', site+'/again', site+'/again')
        before_restart, steps = steps, []
        for label, expected in [('changed', [strict[0], lax[1]]), ('restored', lax)]:
            entry, final = other+'/check-'+label, site+'/verify-'+label
            page(entry, [], navigate(final, 'GET'))
            if label == 'changed':
                page(final, expected+unrestricted, **swap(label, 'Strict', 'Lax'))
            else:
                page(final, expected+unrestricted, title(label))
            start(label, entry, final)
        try:
            yield [first, before_restart, steps]
            assert visits == [(url, True) for url in plan], visits
        finally:
            print('SameSite navigation requests', len(visits), 'of', len(plan), flush=True)


def cli(binary, secure=False):
    with TemporaryDirectory() as folder:
        env = dict(os.environ, HOME=folder, LANG='C.UTF-8')
        tls = None
        if secure:
            cert, key = Path(folder)/'root.pem', Path(folder)/'root.key'
            run(['openssl', 'req', '-x509', '-nodes', '-newkey', 'rsa:2048', '-keyout', key,
                 '-out', cert, '-days', '1', '-subj', '/CN=mmb.test',
                 '-addext', 'subjectAltName=DNS:mmb.test,DNS:page.mmb.test'], check=True, stderr=-1)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert, key)
            env['MMB_CA_FILE'] = str(cert)
        with scenario(tls=tls) as rounds:
            for steps in rounds:
                for url, title, _ in steps:
                    result = run([binary, '--config', Path(folder)/'settings.mmb', '--title',
                                  '--require-landlock', '--allow-ip', '127.0.0.1', '--timeout', '18',
                                  '--wait-ms', '1100', url], cwd=folder, env=env, text=True,
                                 stdout=-1, check=True, timeout=30).stdout.strip()
                    print('Linux navigation', url, result, flush=True)
                    assert result == title, (result, title)


if __name__ == '__main__':
    cli(Path(sys.argv[1]).resolve())
