"""Synthetic reading settings on two loopback sites, inspected in the DOM and on the wire."""
from base64 import b64encode
from contextlib import contextmanager, ExitStack
from hashlib import sha1
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import ssl
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from threading import Thread


PAGE = r'''<!doctype html><meta charset=utf-8><body><script>
const test = CASE;
function finish(result) {
  if (test.parent) parent.postMessage(result, test.parent);
  else document.title = result === 'ok' ? 'Context-'+test.label : 'Context-error-'+result;
}
function check(step) {
  const actual = document.cookie.split(';').map(s=>s.trim()).filter(s=>s.startsWith('ctx_'));
  if (actual.join(';') !== test.visible) throw Error(test.label+'-'+step);
}
async function probe(path, credentials) {
  const reply = await fetch(path, {credentials, cache:'no-store'});
  if (!reply.ok || await reply.text() !== 'ok') throw Error(test.label+'-'+credentials);
  check(credentials);
}
function socket(url) {
  return new Promise((resolve,reject)=>{
    const ws = new WebSocket(url);
    ws.onmessage = event => {
      ws.close();
      if (event.data === 'ok') resolve(); else reject(Error(test.label+'-ws-cookie'));
    };
    ws.onerror = () => reject(Error(test.label+'-ws'));
  });
}
(async()=>{
  if (!test.matched) throw Error(test.label+'-header');
  check('before');
  if (test.partitioned) {
    document.cookie = 'ctx_local=only; Secure; SameSite=None; Partitioned; Path=/; Max-Age=600';
    check('partitioned');
  }
  if (test.blocked) {
    document.cookie = 'ctx_style=changed; Path=/; Max-Age=300';
    document.cookie = 'ctx_extra=added; Path=/; Max-Age=300';
    check('write');
  }
  if (test.probes) {
    await probe(test.path+'-include', 'include');
    await probe(test.path+'-omit', 'omit');
    await probe(test.path+'-normal', 'same-origin');
    await socket('ws://'+location.host+test.path+'-ws');
  }
  if (test.differentPort) {
    for (const [target, credentials] of [[test.differentPort+'/same-site', 'include'],
        [test.differentPort+'/same-origin', 'same-origin'], [test.thirdParty+'/cross', 'include']]) {
      await fetch(target, {mode:'no-cors', credentials, cache:'no-store'});
      check('different-origin');
    }
    await socket(test.thirdParty.replace('http:', 'ws:')+'/cross-ws');
  }
  if (test.redirect) {
    const image = new Image();
    await new Promise(resolve=>{
      image.onload = image.onerror = resolve;
      image.src = test.redirect;
    });
    check('redirect');
  }
  if (!test.child) return finish('ok');
  const frame = document.createElement('iframe');
  frame.src = test.child;
  addEventListener('message', event=>{
    if (event.source === frame.contentWindow && event.origin === new URL(test.child).origin)
      finish(event.data);
  });
  document.body.appendChild(frame);
})().catch(e=>finish(e.message));
</script>'''


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def do_GET(self):
        self.close_connection = True
        scheme = 'https://' if isinstance(self.connection, ssl.SSLSocket) else 'http://'
        url = scheme + self.headers['Host'] + self.path
        step = self.server.plan.get(url)
        if not step:
            return self.send_error(404)
        pairs = sorted(pair.strip() for header in self.headers.get_all('Cookie', [])
                       for pair in header.split(';') if pair.strip().startswith('ctx_'))
        matched = pairs == sorted(step['expected'])
        self.server.visits.append((url, matched))
        print('Cookie context', self.path, 'matched', matched, 'count', len(pairs), flush=True)
        if step.get('socket'):
            assert self.headers['Upgrade'].lower() == 'websocket'
            key = self.headers['Sec-WebSocket-Key'].encode('ascii')
            # RFC 6455 section 4.2.2. Send one text frame and a normal close.
            accept = b64encode(sha1(key + b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest())
            self.send_response(101)
            self.send_header('Upgrade', 'websocket')
            self.send_header('Connection', 'Upgrade')
            self.send_header('Sec-WebSocket-Accept', accept.decode('ascii'))
            self.end_headers()
            self.wfile.write((b'\x81\x02ok' if matched else b'\x81\x02no') + b'\x88\x02\x03\xe8')
            self.connection.settimeout(5)
            self.rfile.read(2)
            return
        body = b'ok' if matched else b'mismatch'
        if 'page' in step:
            body = PAGE.replace('CASE', json.dumps(dict(step['page'], matched=matched))).encode()
        self.send_response(302 if 'location' in step else 200)
        if 'location' in step:
            self.send_header('Location', step['location'])
        for value in step.get('updates', []):
            self.send_header('Set-Cookie', value+'; Path=/; Max-Age=600')
        self.send_header('Content-Type', 'text/html' if 'page' in step else 'text/plain')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def scenario(reverse=None):
    with ExitStack() as stack:
        visits, plan = [], {}

        def listen(device_port):
            server = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', 0), Handler))
            server.plan, server.visits = plan, visits
            Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
            if reverse:
                reverse('reverse', f'tcp:{device_port}', f'tcp:{server.server_port}')
                return device_port
            return server.server_port

        port = listen(8767)
        first, other = f'http://127.0.0.1:{port}', f'http://localhost:{port}'
        same = f'http://127.0.0.1:{listen(8766)}'
        changes = ['ctx_style=changed', 'ctx_extra=added']
        rounds = [[], []]
        for label, chain in [('seedA', [first]), ('seedB', [other]), ('same', [first, same]),
                             ('embedded', [first, other]), ('nested', [first, other, first]),
                             ('redirect', [first]), ('backB', [other]), ('backA', [first])]:
            rounds[int(label.startswith('back'))].append((chain[0]+'/'+label+'-0', 'Context-'+label))
            for i, origin in enumerate(chain):
                path = f'/{label}-{i}'
                host = 'B' if origin == other else 'A'
                blocked = i > 0 and label != 'same'
                seed = label.startswith('seed')
                visible = '' if blocked else 'ctx_style='+host
                sent = [] if blocked else [visible, 'ctx_hint='+host]
                probes = i == len(chain)-1 and label in ('same', 'embedded', 'nested', 'seedA')
                page = dict(path=path, label=label, visible=visible, blocked=blocked, probes=probes)
                if i:
                    page['parent'] = chain[i-1]
                if i+1 < len(chain):
                    page['child'] = chain[i+1]+f'/{label}-{i+1}'
                updates = [visible, 'ctx_hint='+host+'; HttpOnly'] if seed else changes if blocked else []
                plan[origin+path] = dict(page=page, expected=[] if seed else sent, updates=updates)
                if probes:
                    plan[origin+path+'-include'] = dict(expected=sent, updates=changes if blocked else [])
                    plan[origin+path+'-omit'] = dict(expected=[], updates=changes)
                    plan[origin+path+'-normal'] = dict(expected=sent)
                    plan[origin+path+'-ws'] = dict(expected=sent, socket=True)
                if label == 'redirect':
                    page.update(differentPort=same, thirdParty=other)
                    plan[same+'/same-site'] = dict(expected=sent)
                    plan[same+'/same-origin'] = dict(expected=[], updates=changes)
                    plan[other+'/cross'] = dict(expected=[], updates=changes)
                    plan[other+'/cross-ws'] = dict(expected=[], socket=True)
                    page['redirect'] = first+'/start'
                    plan[first+'/start'] = dict(expected=sent, location=other+'/away')
                    plan[other+'/away'] = dict(expected=[], location=first+'/return', updates=changes)
                    plan[first+'/return'] = dict(expected=[], updates=changes)
        try:
            yield rounds
            assert visits == [(url, True) for url in plan], visits
        finally:
            print('Cookie context requests', len(visits), 'of', len(plan), flush=True)


def schemeful_sites(exe):
    """Real DNS, HTTP and TLS on the CI VM's private loopback interface."""
    with TemporaryDirectory() as folder, ExitStack() as stack:
        cert, key = Path(folder)/'root.pem', Path(folder)/'root.key'
        run(['openssl', 'req', '-x509', '-nodes', '-newkey', 'rsa:2048', '-keyout', key,
             '-out', cert, '-days', '1', '-subj', '/CN=mmb.test',
             '-addext', 'subjectAltName=DNS:mmb.test,DNS:page.mmb.test'], check=True, stderr=-1)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        visits, plan = [], {}

        def listen(tls):
            server = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', 0), Handler))
            server.plan, server.visits = plan, visits
            if tls:
                server.socket = context.wrap_socket(server.socket, server_side=True)
            Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
            return server.server_port

        port = listen(True)
        first, same = f'https://mmb.test:{port}', f'https://page.mmb.test:{port}'
        plain = f'http://page.mmb.test:{listen(False)}'
        visible = 'ctx_style=secure'
        sent = [visible, 'ctx_hint=server']
        updates = [visible+'; Secure; Domain=mmb.test', 'ctx_hint=server; Secure; HttpOnly; Domain=mmb.test',
                   'ctx_partition=only; Secure; SameSite=None; Partitioned']
        plan[first+'/secure'] = dict(expected=[], updates=updates,
            page=dict(label='secure', visible=visible, partitioned=True))
        for label, outer, blocked in [('related', same, False), ('different', plain, True)]:
            expected = [] if blocked else sent
            child = first+'/inner-'+label
            plan[outer+'/'+label] = dict(expected=expected,
                page=dict(label=label, visible='' if blocked else visible, child=child))
            plan[child] = dict(expected=expected, updates=['ctx_unwanted=ignored; Secure'] if blocked else [],
                page=dict(parent=outer, label=label, visible='' if blocked else visible, blocked=blocked))
        plan[first+'/again'] = dict(expected=sent, page=dict(label='again', visible=visible))
        for url, step in plan.items():
            if 'parent' in step['page']:
                continue
            title = run([exe, '--config', Path(folder)/'profile'/'settings.mmb', '--title',
                         '--timeout', '15', '--wait-ms', '1100', '--allow-ip', '127.0.0.1',
                         '--require-landlock', url], cwd=folder, stdout=-1, check=True, text=True,
                        timeout=25, env=dict(HOME=folder, LANG='C.UTF-8', MMB_CA_FILE=str(cert))).stdout.strip()
            print('Cookie scheme', url, title, flush=True)
            assert title == 'Context-'+step['page']['label'], title
        assert visits == [(url, True) for url in plan], visits
        print('Verified six HTTP(S) visits across schemes, sibling hosts and restarts', flush=True)


if __name__ == '__main__':
    exe = Path(sys.argv[1]).resolve()
    with TemporaryDirectory() as folder, scenario() as rounds:
        for steps in rounds:
            for url, title in steps:
                result = run([exe, '--config', Path(folder)/'settings.mmb', '--title', '--require-landlock',
                              '--timeout', '15', '--wait-ms', '2200', url], cwd=folder, text=True,
                             stdout=-1, check=True, timeout=30).stdout.strip()
                print('Linux cookie context', url, result, flush=True)
                assert result == title, (result, title)
