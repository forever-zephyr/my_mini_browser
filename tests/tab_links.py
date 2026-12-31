"""Click real target=_blank anchors and inspect both sides of a tab switch."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        server = self.server
        url = 'http://'+self.headers['Host']+self.path
        if self.path == '/favicon.ico':
            return self.send_error(404)
        cookies = sorted(v.strip() for line in self.headers.get_all('Cookie', [])
                         for v in line.split(';') if v.strip().startswith('link_'))
        server.requests.append((url, cookies))
        print('Tab link GET', url, cookies, flush=True)
        if self.path == '/seed':
            body = '<title>Link-seeded</title>'
        elif self.path == '/direct':
            body = '<title>Link-direct</title>'
        elif self.path == '/embedded':
            body = '''<iframe style="position:fixed;inset:0;border:0;width:100%;height:100%"
                onload="document.title='Link-embedded'"
                srcdoc="<a href='/inner' target='_blank' style='position:fixed;inset:0;background:#df4422'
                  onclick='if(event.isTrusted) parent.postMessage(1,&quot;*&quot;)'></a>"></iframe>
                <script>onmessage = e => {
                  if (e.source === frames[0] && e.data === 1) document.title = 'Link-child-clicked';
                };</script>'''
        elif self.path == '/form':
            body = '''<title>Link-form</title>
              <form target="_blank" action="/submitted"
                onsubmit="document.title='Link-form-submitted'">
              <button style="position:fixed;inset:0;width:100%;height:100%;background:#df4422"></button>
              </form>'''
        elif self.path == '/source':
            body = '''<style>a {position:fixed;inset:0;background:#df4422}</style>
            <a id="link" target="_bLaNk" href="/same?key=1#section"></a>
            <script>
              sessionStorage.setItem('draft','retained');
              const link = document.querySelector('#link');
              const synthetic = document.createElement('a');
              synthetic.href = '/script'; synthetic.target = '_blank';
              window.open('/popup');
              synthetic.click();
              let count = 0;
              document.title = 'Link-source-0';
              link.onclick = e => {
                if (!e.isTrusted) return;
                document.title = 'Link-clicked-'+count;
                // These attempts share the real click's transient activation.
                window.open('/popup-in-handler');
                synthetic.click();
                if (count === 2) {
                  e.preventDefault();
                  document.title = 'Link-cancelled';
                }
              };
              document.onvisibilitychange = () => {
                if (document.hidden) return;
                if (sessionStorage.getItem('draft') !== 'retained') {
                  document.title = 'Link-error-draft'; return;
                }
                ++count;
                link.href = count === 1 ? 'CROSS/cross' : '/cancelled';
                document.title = 'Link-source-'+count;
              };
            </script>'''.replace('CROSS', server.other)
        elif self.path in ('/same?key=1', '/cross'):
            name = 'same' if self.path.startswith('/same') else 'cross'
            server.loads[name] += 1
            label = f'Link-{name}-{server.loads[name]}'
            body = '''<script>
              document.title = window.opener === null && !sessionStorage.getItem('draft') &&
                (location.pathname !== '/same' || location.hash === '#section')
                ? 'LABEL' : 'Link-error-context';
            </script>'''.replace('LABEL', label)
        else:
            body = '<title>Link-error-unrequested</title>'
        data = ('<!doctype html><meta charset="utf-8">'+body).encode()
        self.send_response(200)
        if self.path in ('/seed', '/source'):
            for mode in ('Strict', 'Lax'):
                self.send_header('Set-Cookie', f'link_{mode}=1; SameSite={mode}; Path=/; Max-Age=3600')
        self.send_header('Content-Type', 'text/html')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@contextmanager
def site(reverse=None):
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        port = server.server_port
        if reverse:
            reverse('reverse', 'tcp:8767', f'tcp:{port}')
            port = 8767
        server.site = f'http://127.0.0.1:{port}'
        server.other = f'http://localhost:{port}'
        server.loads = dict(same=0, cross=0)
        server.requests = []
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
        finally:
            server.shutdown()
            print('Tab link requests', server.requests, flush=True)
        assert server.requests == [
            (server.other+'/seed', []), (server.site+'/source', []),
            (server.site+'/same?key=1', ['link_Lax=1', 'link_Strict=1']),
            (server.other+'/cross', ['link_Lax=1']), (server.other+'/cross', ['link_Lax=1']),
            (server.site+'/embedded', ['link_Lax=1', 'link_Strict=1']),
            (server.site+'/form', ['link_Lax=1', 'link_Strict=1']),
            (server.other+'/direct', ['link_Lax=1', 'link_Strict=1'])
        ], server.requests


def check(server, visit, expect, click, close, reload):
    visit(server.other+'/seed')
    expect('Link-seeded', server.other+'/seed', False)
    source = server.site+'/source'
    visit(source)
    expect('Link-source-0', source, False)
    for n, (name, target) in enumerate([('same', server.site+'/same?key=1#section'),
                                        ('cross', server.other+'/cross')], 1):
        click()
        expect('Link-'+name+'-1', target, True)
        if name == 'cross':
            reload()
            expect('Link-cross-2', target, True)
        close()
        expect('Link-source-'+str(n), source, False)
    click()
    expect('Link-cancelled', source, False)
    for path, ready, clicked in (('/embedded', 'Link-embedded', 'Link-child-clicked'),
                                  ('/form', 'Link-form', 'Link-form-submitted')):
        visit(server.site+path)
        expect(ready, server.site+path, False)
        click()
        expect(clicked, server.site+path, False)
    # Check the cross-site target really did store its Strict preference.
    # Otherwise absence on the link and reload would pass for the wrong reason.
    visit(server.other+'/direct')
    expect('Link-direct', server.other+'/direct', False)


def android(ui):
    first = ui.processes()
    assert set(first) == {'host', 'page0'}

    def expect(label, url, new):
        ui.find('·  '+label, 80, stop='Link-error-')
        assert ui.find('android.widget.EditText').get('text') == url
        assert ui.find('标签页').get('text') == ('2' if new else '1')
        current = ui.processes()
        assert first.items() <= current.items()
        if new:
            assert set(current) == {'host', 'page0', 'page1'}
        print('Android', label, current, flush=True)

    def close():
        ui.tap(ui.find('标签页'))
        ui.tap(ui.find('关闭当前页'))

    with site(ui.adb) as server:
        check(server, ui.visit, expect, lambda: ui.adb('shell', 'input', 'tap', *ui.screen(False)),
              close, lambda: ui.tap(ui.find('刷新')))
