"""Exercise actual Blink multipart encoders and verify the bytes received over HTTP."""
from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread


payload = bytes(range(256)) * 256 + b'\x00\xff\x00'
page = """<!doctype html><meta charset=utf-8><title>Upload-start</title>
<form method=post enctype="multipart/form-data" action="/submit">
<input name=note value="读书笔记"><input name=book type=file multiple>
<input name=tail value="done"></form>
<script>
async function upload() {
  const bytes = Uint8Array.from({length:65536}, (_, i) => i % 256);
  const source = new Blob(['prefix', bytes, 'suffix']);
  const file = new File([source.slice(6, 65542), new Uint8Array([0,255,0])],
                        'book.bin', {type:'application/octet-stream'});
  async function post(url, body) {
    document.title = 'Upload-' + url.slice(1);
    const response = await fetch(url, {method:'POST', body});
    if (!response.ok || await response.text() !== 'accepted') throw Error(url);
  }
  await post('/raw', file);
  const empty = new File([], 'empty.txt', {type:'text/plain'});
  await post('/empty', empty);
  const multipart = new FormData();
  multipart.append('note', '读书笔记');
  multipart.append('book', file);
  multipart.append('book', empty);
  multipart.append('tail', 'done');
  await post('/parts', multipart);
  const files = new DataTransfer();
  files.items.add(file);
  files.items.add(empty);
  const form = document.forms[0];
  const chooser = form.elements.book;
  chooser.required = true;
  for (const multiple of [false, true]) {
    chooser.multiple = multiple;
    if (!chooser.validity.valueMissing || !chooser.validationMessage) throw Error('required');
  }
  chooser.files = files.files;
  if (chooser.files.length !== 2 || !chooser.validity.valid || chooser.validationMessage) throw Error('files');
  form.submit();
}
upload().catch(e => document.title='Upload-error-'+e.message);
</script>""".encode()


def parts(content_type, data):
    message = BytesParser(policy=policy.default).parsebytes(
        b'Content-Type: '+content_type.encode('ascii')+b'\r\n\r\n'+data)
    if message.get_content_type() != 'multipart/form-data' or message.defects:
        print('Multipart errors', message.defects, flush=True)
        return False
    actual = [(part.get_param('name', header='content-disposition'), part.get_filename(),
               part.get_content_type(), part.get_payload(decode=True)) for part in message.iter_parts()]
    print('Upload parts', [(name, filename, mime, len(body)) for name, filename, mime, body in actual],
          flush=True)
    return actual == [('note', None, 'text/plain', '读书笔记'.encode()),
                      ('book', 'book.bin', 'application/octet-stream', payload),
                      ('book', 'empty.txt', 'text/plain', b''), ('tail', None, 'text/plain', b'done')]


class Receiver(BaseHTTPRequestHandler):
    def reply(self, data, status=200, location=None):
        self.send_response(status)
        if location:
            self.send_header('Location', location)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.server.seen.append(('GET', self.path))
        if self.path == '/after':
            return self.reply(b'<title>After-upload</title>')
        self.reply(page if self.path == '/start' else b'Unexpected GET')

    def do_POST(self):
        self.connection.settimeout(8)
        length = int(self.headers.get('Content-Length', '-1'))
        mime = self.headers.get('Content-Type', '')
        print('Upload received', self.path, length, mime, flush=True)
        body = self.rfile.read(length) if 0 <= length <= 100000 else b''
        print('Upload body bytes', self.path, len(body), flush=True)
        if self.path == '/raw':
            valid = mime == 'application/octet-stream' and body == payload
        elif self.path == '/empty':
            valid = mime == 'text/plain' and length == 0 and body == b''
        else:
            valid = parts(mime, body)
        valid &= len(body) == length
        if self.path == '/parts':
            self.server.fetch_body = (mime, body)
        if self.path in ('/again', '/accepted'):
            valid &= self.server.fetch_body == (mime, body)
        if self.path == '/submit':
            self.server.original = (mime, body)
        if self.path == '/receipt':
            valid &= self.server.original == (mime, body)
        self.server.seen.append(('POST' if valid else 'mismatch', self.path))
        if not valid:
            return self.reply(b'<title>Upload-error-body</title>', 400)
        if self.path == '/parts':
            return self.reply(b'', 308, '/again')
        if self.path == '/again':
            return self.reply(b'', 307, '/accepted')
        if self.path == '/submit':
            return self.reply(b'', 307, '/receipt')
        if self.path == '/receipt':
            count = self.server.seen.count(('POST', '/receipt'))
            script = '<script>onload=()=>location.reload()</script>' if count == 1 else ''
            return self.reply(f'<title>Uploaded-{count}</title>{script}'.encode())
        self.reply(b'accepted')


expected = [('GET', '/start')] + [('POST', path) for path in (
    '/raw', '/empty', '/parts', '/again', '/accepted', '/submit', '/receipt')]


@contextmanager
def receiver(reverse=None):
    with ThreadingHTTPServer(('127.0.0.1', 0), Receiver) as server:
        server.seen = []
        server.original = None
        server.fetch_body = None
        port = server.server_port
        if reverse:
            reverse('reverse', 'tcp:8767', f'tcp:{port}')
            port = 8767
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f'http://127.0.0.1:{port}', server.seen
        finally:
            server.shutdown()
            print('Upload sequence', server.seen, flush=True)


def exercise(visit, action, choose, check, reverse=None):
    with receiver(reverse) as (base, seen):
        visit(base+'/start')
        choose(False)
        check('Uploaded-1', base+'/receipt')
        assert seen == expected, seen
        action('refresh')
        choose(True)
        check('Uploaded-2', base+'/receipt')
        replay = expected + [('POST', '/receipt')]
        assert seen == replay, seen
        visit(base+'/after')
        check('After-upload', base+'/after')
        replay.append(('GET', '/after'))
        action('back')
        choose(False)
        check('After-upload', base+'/after')
        assert seen == replay, seen
        action('back')
        choose(True)
        check('Uploaded-3', base+'/receipt')
        assert seen == replay + [('POST', '/receipt')], seen
        print('Files, 308 and 307, cancellation and exact reload and history replay verified', flush=True)


if __name__ == '__main__':
    import os
    from pathlib import Path
    import subprocess
    import sys
    from tempfile import TemporaryDirectory

    binary = Path(sys.argv[1]).resolve()
    with TemporaryDirectory() as work, receiver() as (base, seen):
        command = [binary, '--config', Path(work)/'settings.mmb', '--title', '--require-landlock',
                   '--allow-ip', '127.0.0.1', '--timeout', '20', '--wait-ms', '3500', base+'/start']
        env = dict(os.environ, HOME=work, LANG='C.UTF-8')
        result = subprocess.run(command, cwd=work, env=env, text=True, capture_output=True, timeout=30)
        print('Upload CLI', result.returncode, result.stdout, result.stderr, flush=True)
        if 'Page worker terminated by signal' in result.stderr and Path('linux-symbols.txt').exists():
            from realtime import diagnose_linux
            seen.clear()
            diagnose_linux(command, work, env)
            raise AssertionError('Original upload worker crashed')
        assert result.returncode == 0 and result.stdout.strip() == 'Uploaded-1'
        assert seen == expected, seen
        assert 'Form resubmission skipped in non-interactive mode' in result.stderr
