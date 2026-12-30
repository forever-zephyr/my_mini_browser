"""Real host file dialogs and a byte-checking receiver on a disposable runner."""
from email import policy
from email.parser import BytesParser
from http.server import ThreadingHTTPServer
from threading import Event, Thread
from uploads import Receiver, payload


binary = '读本.bin'
empty = 'empty-file.txt'
oversize = 'large-file.bin'
fixtures = {binary: payload, empty: b'', oversize: bytes(16*1024*1024+1)}
page = r"""<!doctype html><meta charset=utf-8><title>Pick-loading</title>
<style>html{background:#df4422}input{position:fixed;inset:0;width:100%;height:100%;opacity:0}</style>
<form><input type=file name=book required></form>
<script>
const form = document.forms[0], original = form.elements.book;
const moved = location.pathname === '/moved';
let phase = moved ? 5 : 0, events = '', first, detached, failed = false, activated = false;
function fail(reason) { failed = true; document.title = 'Pick-error-'+reason; }
function ready(label) { if (!failed) document.title = 'Pick-'+label; }
function connect(control) {
  control.onclick = e => {
    if (!e.isTrusted) return;
    if (moved && control.files.length) return fail('unexpected-selection');
    activated = true;
    ready('clicked-'+phase);
  };
  control.oninput = () => { events += 'i'; };
  control.onchange = () => finish(control, 'c').catch(e => fail(e.message));
  control.oncancel = () => finish(control, 'x').catch(e => fail(e.message));
}
async function finish(control, event) {
  if (!activated) return fail('unsolicited');
  activated = false;
  events += event;
  if (control !== form.elements.book || !control.isConnected) return fail('stale');
  if (events !== (phase === 1 || phase === 2 ? 'x' : 'ic')) return fail('events-'+phase+events);
  const files = control.files;
  if (files.length !== (phase === 3 ? 2 : 1) || !control.checkValidity() ||
      control.value !== 'C:\\fakepath\\'+files[0].name ||
      [...files].some(f => f.webkitRelativePath)) return fail('list-'+phase);
  if (phase === 0) first = files[0];
  if (event === 'x' && files[0] !== first) return fail('lost');
  const response = await fetch('/upload/'+phase, {method:'POST', body:new FormData(form)});
  if (!response.ok) return fail('body-'+phase);
  events = '';
  if (++phase === 3) control.multiple = true;
  if (phase === 4) {
    control.addEventListener('click', () => setTimeout(async () => {
      detached = control;
      const next = document.createElement('input');
      next.type = 'file'; next.name = 'book'; next.required = true;
      control.replaceWith(next);
      connect(next);
      await fetch('/detached');
      ready('replaced');
    }, 0), {once:true});
  }
  if (phase === 5 && (detached.files !== filesBeforeRemoval || detached.files.length !== 2))
    return fail('changed-detached');
  if (phase === 4) filesBeforeRemoval = files;
  if (phase === 5) {
    control.addEventListener('click', async () => {
      const start = await fetch('/navigate');
      if (!start.ok) return fail('navigation');
      location.replace('/moved');
    }, {once:true});
  }
  ready(['', 'one', 'cancel', 'limit', 'many', 'done', 'fresh'][phase]);
}
let filesBeforeRemoval;
connect(original);
if (moved) {
  onload = () => { ready('moved'); fetch('/settled'); };
} else {
  original.click(); // No user gesture. Neither native UI nor events are permitted.
  try { original.showPicker(); fail('activation'); }
  catch (e) { if (e.name !== 'NotAllowedError') fail('gesture'); }
  setTimeout(() => ready('ready'), 300);
}
</script>""".encode()


class Picker(Receiver):
    def do_GET(self):
        if self.path == '/detached':
            self.server.detached.set()
        if self.path == '/navigate' and not self.server.navigate.wait(45):
            return self.reply(b'timeout', 504)
        if self.path == '/settled':
            self.server.settled.set()
        self.reply(page if self.path in ('/start', '/moved') else b'')

    def do_POST(self):
        self.connection.settimeout(8)
        length = int(self.headers.get('Content-Length', '-1'))
        mime = self.headers.get('Content-Type', '')
        data = self.rfile.read(length) if 0 <= length <= 100000 else b''
        message = BytesParser(policy=policy.default).parsebytes(
            b'Content-Type: '+mime.encode('ascii')+b'\r\n\r\n'+data)
        parts = sorted((part.get_param('name', header='content-disposition'), part.get_filename(),
                        part.get_content_type(), part.get_payload(decode=True)) for part in message.iter_parts())
        print('Picker HTTP', self.path, [(key, ascii(name), kind, len(body))
                                        for key, name, kind, body in parts], flush=True)
        expected = [('book', binary, 'application/octet-stream', payload)]
        if self.path == '/upload/3':
            expected.append(('book', empty, 'text/plain', b''))
        valid = (message.get_content_type() == 'multipart/form-data' and not message.defects
                 and len(data) == length and parts == sorted(expected))
        self.server.received.append(self.path if valid else 'mismatch')
        self.reply(b'ok' if valid else b'bad', 200 if valid else 400)


def exercise(visit, select, check, reverse=None):
    with ThreadingHTTPServer(('127.0.0.1', 0), Picker) as server:
        server.received, server.detached = [], Event()
        server.navigate, server.settled = Event(), Event()
        port = server.server_port
        if reverse:
            reverse('reverse', 'tcp:8767', f'tcp:{port}')
            port = 8767
        site = f'http://127.0.0.1:{port}'
        url = site+'/start'
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            visit(url)
            check('Pick-ready', url)
            for names, state in [([binary], 'one'), ([], 'cancel'), ([oversize], 'limit'),
                                 ([binary, empty], 'many'), ([empty], 'replaced'), ([binary], 'done')]:
                print('Picker stage', state, flush=True)
                select(site, names, server.detached if state == 'replaced' else None)
                check('Pick-'+state, url)
            assert server.received == [f'/upload/{n}' for n in range(5)], server.received
            print('Native selection, cancellation, size rejection, multiple and stale input verified', flush=True)

            def navigate():
                # Release the outstanding Fetch only once the platform picker
                # is on screen. Wait for the replacement document to load.
                server.navigate.set()
                assert server.settled.wait(25), 'Top-level navigation did not finish in the picker'

            select(site, [empty], None, navigate)
            check('Pick-moved', site+'/moved')
            select(site, [binary], None)
            check('Pick-fresh', site+'/moved')
            assert server.received == [f'/upload/{n}' for n in range(6)], server.received
            print('Stale document discarded and fresh user selection verified', flush=True)
        finally:
            server.navigate.set()
            server.shutdown()
