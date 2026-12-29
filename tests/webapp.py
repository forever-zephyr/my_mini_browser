"""Run a small shopping-list application on a real, isolated HTTP origin."""
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep
import json
import os
import sys


title = 'Basket-42'
summary = '合计 42 元'
routes = [('#traverse', 'Basket-forward'), ('#limit', 'History-branch-2')]
# Optional diagnostics for repeated cold document loads. Keep the same modules
# and real POST, and never retry a failed or stalled iteration.
watch = '''<script>
  const step = Number(new URL(location.href).searchParams.get('step'));
  let stage = 'waiting';
  addEventListener('error', e => {
    stage = e.target instanceof HTMLScriptElement ? 'module-error' : 'script-error';
  }, true);
  addEventListener('unhandledrejection', () => stage = 'rejection');
  addEventListener('DOMContentLoaded', () => {
    if (stage === 'waiting') stage = 'dom-ready';
  });
  const start = performance.now();
  const poll = setInterval(() => {
    if (document.title === 'Basket-42') {
      clearInterval(poll);
      if (step < REPEATS) location.replace('/app?step=' + (step+1));
      else document.title = 'Completed-' + step;
    } else if (performance.now()-start > 12000) {
      clearInterval(poll);
      document.title = 'Stopped-' + step + '-' + stage + '-' + document.readyState + '-' + document.title;
    }
  }, 80);
</script>'''
assets = {
    '/app': ('text/html', '''<!doctype html><meta charset="utf-8">
      <title>Loading basket</title><main>Loading</main>
      <script type="module" src="/basket.mjs"></script>'''),
    '/price.mjs': ('text/javascript', '''
      export const total = items => items.reduce((sum, item) => sum + item.price * item.count, 0);
    '''),
    '/basket.mjs': ('text/javascript', '''
      import {total} from './price.mjs';
      const result = document.querySelector('main');
      async function load() {
        document.title = 'Fetching';
        const response = await fetch('/items.json');
        const items = await response.json();
        if (!response.ok || items[0].name !== '书') throw Error('items');
        const amount = total(items);
        document.title = 'Canvas';
        const ctx = document.createElement('canvas').getContext('2d');
        ctx.fillStyle = '#c54a17';
        ctx.fillRect(1, 1, 3, 3);
        if (ctx.getImageData(2, 2, 1, 1).data.join() !== '197,74,23,255') throw Error('pixels');
        document.title = 'History';
        const traverse = location.hash === '#traverse';
        const limit = location.hash === '#limit';
        history.pushState({amount}, '', '/basket/' + amount);
        if (history.state.amount !== amount || location.pathname !== '/basket/42') throw Error('route');
        document.title = 'WebCrypto';
        const body = JSON.stringify({item:items[0].name, amount:history.state.amount});
        const bytes = new TextEncoder().encode(body);
        const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
        const checksum = Array.from(digest, n => n.toString(16).padStart(2,'0')).join('');
        // Only exercise public browser APIs on this temporary loopback origin.
        // Neither the ephemeral key nor the local round trip goes on the wire.
        for (const name of ['AES-CBC', 'AES-CTR']) {
          document.title = name;
          const key = await crypto.subtle.generateKey({name, length:128}, false, ['encrypt','decrypt']);
          const iv = crypto.getRandomValues(new Uint8Array(16));
          const algorithm = name === 'AES-CBC' ? {name,iv} : {name,counter:iv,length:64};
          const encoded = await crypto.subtle.encrypt(algorithm, key, bytes);
          const decoded = await crypto.subtle.decrypt(algorithm, key, encoded);
          if (new TextDecoder().decode(decoded) !== body) throw Error('round trip');
        }
        document.title = 'Saving';
        const saved = await fetch('/save', {method:'POST', body,
          headers:{'Content-Type':'application/json','X-Body-SHA256':checksum}});
        if (!saved.ok) throw Error('save');
        const receipt = await saved.json();
        result.textContent = receipt.text;
        document.title = 'Basket-' + receipt.amount;
        if (limit) {
          for (let n = 1; n <= 55; n++) history.pushState({n}, '', '/step/' + n);
          if (history.length !== 50) throw Error('history length ' + history.length);
          addEventListener('popstate', event => {
            if (location.pathname !== '/step/6' || event.state?.n !== 6) {
              document.title = 'Wrong-oldest-entry';
              return;
            }
            setTimeout(() => {
              history.pushState({branch:true}, '', '/branch');
              if (history.state.branch && location.pathname === '/branch')
                document.title = 'History-branch-' + history.length;
            }, 30);
          }, {once:true});
          setTimeout(() => history.go(-49), 30);
          return;
        }
        let route = 0;
        addEventListener('popstate', event => {
          ++route;
          if (route === 1 && event.state === null && location.pathname === '/app' &&
              location.hash === (traverse ? '#traverse' : '')) {
            document.title = 'Items-back';
            if (traverse) setTimeout(() => history.forward(), 30);
          } else if (route === 2 && document.title === 'Items-back' && event.state?.amount === amount &&
                     location.pathname === '/basket/42' && !location.hash)
            document.title = 'Basket-forward';
          else document.title = 'Unexpected-route-' + route;
        });
        if (traverse) setTimeout(() => history.back(), 30);
      }
      load().catch(error => { result.textContent = document.title += '-' + error.message; });
    '''),
    '/items.json': ('application/json', '[{"name":"书","price":12,"count":3},{"name":"笔","price":6,"count":1}]'),
}


class Basket(BaseHTTPRequestHandler):
    def reply(self, mime, text):
        body = text.encode()
        self.send_response(200)
        self.send_header('Content-Type', mime+'; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        if self.server.split and self.path.endswith('.mjs'):
            # Send enough text to start parsing. Hold the rest of the script
            # back to exercise asynchronous body reads and the final EOF.
            cut = len(body)//2
            self.wfile.write(body[:cut])
            self.wfile.flush()
            sleep(.12)
            body = body[cut:]
        self.wfile.write(body)

    def do_GET(self):
        if self.server.repeats > 1 and self.path.startswith('/app?step='):
            self.server.loaded.append('/app')
            mime, html = assets['/app']
            monitor = watch.replace('REPEATS', str(self.server.repeats))
            return self.reply(mime, html.replace('<script type="module"', monitor+'<script type="module"'))
        if self.path != '/favicon.ico':
            self.server.loaded.append(self.path)
        if self.path not in assets:
            return self.send_error(404)
        self.reply(*assets[self.path])

    def do_POST(self):
        n = int(self.headers.get('Content-Length', '0'))
        if self.path != '/save' or not 0 < n <= 1024 or self.headers.get_content_type() != 'application/json':
            return self.send_error(400)
        body = self.rfile.read(n)
        if self.headers.get('X-Body-SHA256') != sha256(body).hexdigest():
            return self.send_error(422, 'Unexpected UTF-8 body digest')
        data = json.loads(body)
        if data != {'item': '书', 'amount': 42}:
            return self.send_error(422)
        self.server.receipts.append(data)
        self.reply('application/json', json.dumps(dict(text=summary, amount=data['amount']), ensure_ascii=False))


@contextmanager
def site(repeats=1, *, split=False):
    with ThreadingHTTPServer(('127.0.0.1', 0), Basket) as server:
        server.loaded, server.receipts = [], []
        server.repeats = repeats
        server.split = split
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server.server_port
            assert sorted(server.loaded) == sorted(list(assets)*repeats) and len(server.receipts) == repeats, (
                server.loaded, server.receipts)
            print('Module import, Fetch, canvas, history, WebCrypto and UTF-8 JSON POST verified', flush=True)
        finally:
            if repeats > 1:
                print('Repeated application receipts', len(server.receipts), 'last paths', server.loaded[-8:], flush=True)
            server.shutdown()


if __name__ == '__main__':
    app = Path(sys.argv[1]).resolve()
    with TemporaryDirectory() as root:
        cases = [(['--title'], '', title, False), ([], '', summary, False), (['--title'], '', title, True)]
        cases.extend((['--title'], fragment, expected, False) for fragment, expected in routes)
        for args, fragment, expected, split in cases:
            with site(split=split) as port:
                result = run([app, '-d', '--wait-ms', '1800', '--timeout', '15', *args,
                              f'http://127.0.0.1:{port}/app{fragment}'], cwd=root,
                             env=dict(os.environ, HOME=root, XDG_CONFIG_HOME=root),
                             timeout=30, stdout=-1, text=True)
                assert result.returncode == 0 and result.stdout.strip() == expected, result
                print('Linux rendered', expected, 'split modules' if split else 'normal', flush=True)
