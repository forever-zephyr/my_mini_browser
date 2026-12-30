"""A single real WebSocket conversation between a browser page and a loopback server."""
from base64 import b64decode, b64encode
from bisect import bisect_right
from contextlib import contextmanager
from hashlib import sha1
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
import os
import re
import ssl
import subprocess
import sys
from page_directory import page_directory


page = """<!doctype html><meta charset="utf-8"><title>Connecting</title>
<script>
const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
const ws = new WebSocket(protocol + '//' + location.host + '/messages');
ws.binaryType = 'arraybuffer';
let reply = false, binary = false, delivered = false;
ws.onopen = () => { document.title = 'Opened'; ws.send('合计 42 元'); };
ws.onmessage = event => {
  if (!reply && event.data === '已收到 42') {
    reply = true;
    document.title = 'Received';
    // Exercise the byte offset of an ArrayBuffer view as well as the
    // extended frame length, null bytes and high-bit data.
    const buffer = new Uint8Array(260).fill(42);
    const view = buffer.subarray(2, 258);
    for (let i = 0; i < view.length; ++i) view[i] = i;
    ws.send(view);
    return;
  }
  if (reply && !binary && event.data instanceof ArrayBuffer && event.data.byteLength === 256 &&
      new Uint8Array(event.data).every((b, i) => b === 255-i)) {
    binary = true;
    document.title = 'Binary OK';
    const bytes = new Uint8Array(event.data);
    const source = new Blob([bytes]);
    const part = new Blob(['片', source.slice(1, 255), new Uint8Array([0, 255])]);
    const across = part.slice(2, -1);
    const large = new Blob([new Uint8Array(65536).map((_, i) => i)]);
    ws.send(source);
    ws.send('next');
    ws.send(part);
    ws.send(across);
    ws.send(large);
    ws.send(new Blob());
    ws.send(new ArrayBuffer(0));
    ws.send(bytes.subarray(bytes.length));
    ws.send('end');
    const queued = source.size + part.size + across.size + large.size + 7;
    document.title = ws.bufferedAmount === queued ? 'Queued' : 'Wrong size';
    return;
  }
  delivered = binary && event.data === 'ok' && document.title === 'Queued' && ws.bufferedAmount === 0;
  document.title = delivered ? 'Delivered' : 'Unexpected reply';
  // Even close() in the same task must not overtake a pending Blob.
  ws.send(new Blob(['最后']));
  ws.close(1000, 'done');
};
ws.onerror = () => { document.title = 'Socket error'; };
ws.onclose = event => {
  document.title = delivered && event.wasClean && event.code === 1000 && event.reason === 'done'
    ? 'Mini-42' : 'Close-' + event.code + '-' + event.wasClean;
};
</script>""".encode()


class Conversation(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def client_frame(self, opcode, expected):
        # Single final uncompressed frames, using the shortest length field.
        size = len(expected)
        if size < 126:
            length = bytes([0x80 | size])
        elif size < 65536:
            length = b'\xfe' + size.to_bytes(2, 'big')
        else:
            length = b'\xff' + size.to_bytes(8, 'big')
        header = self.rfile.read(1+len(length))
        assert header == bytes([0x80 | opcode])+length, header
        mask = self.rfile.read(4)
        payload = self.rfile.read(len(expected))
        assert len(mask) == 4 and len(payload) == size, (len(mask), len(payload), size)
        decoded = bytes(value ^ mask[i % 4] for i, value in enumerate(payload))
        if decoded != expected:
            pos = next(i for i, value in enumerate(decoded) if value != expected[i])
            raise AssertionError(('Payload mismatch', size, pos, decoded[pos], expected[pos]))

    def do_GET(self):
        self.close_connection = True
        if self.path == '/page':
            document = getattr(self.server, 'document', page)
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(document)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(document)
            return
        if self.path != '/messages':
            return self.send_error(404)
        assert self.headers['Origin'] == self.server.origin, self.headers['Origin']
        assert self.headers['Upgrade'].lower() == 'websocket'
        assert self.headers['Connection'].lower() == 'upgrade'
        assert self.headers['Sec-WebSocket-Version'] == '13'
        key = self.headers['Sec-WebSocket-Key'].encode('ascii')
        assert len(b64decode(key, validate=True)) == 16
        # RFC 6455 section 4.2.2 specifies this exact handshake value.
        accept = b64encode(sha1(key + b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest())
        self.send_response(101)
        self.send_header('Upgrade', 'websocket')
        self.send_header('Connection', 'Upgrade')
        self.send_header('Sec-WebSocket-Accept', accept.decode('ascii'))
        self.end_headers()
        self.client_frame(1, '合计 42 元'.encode())
        print('Received the browser text frame', flush=True)
        reply = '已收到 42'.encode()
        self.wfile.write(bytes([0x81, len(reply)]) + reply)
        binary = bytes(range(256))
        self.client_frame(2, binary)
        print('Received the exact 256-byte browser binary frame', flush=True)
        self.wfile.write(b'\x82\x7e\x01\x00' + binary[::-1])
        self.client_frame(2, binary[::-1])
        self.client_frame(1, b'next')
        print('Received the source Blob before the next text frame', flush=True)
        part = '片'.encode() + binary[::-1][1:255] + b'\x00\xff'
        self.client_frame(2, part)
        self.client_frame(2, part[2:-1])
        print('Received exact sliced and composed Blob bytes', flush=True)
        self.client_frame(2, binary * 256)
        print('Received a 65536-byte Blob with the eight-byte length field', flush=True)
        for _ in range(3):
            self.client_frame(2, b'')
        self.client_frame(1, b'end')
        print('Received empty Blob, ArrayBuffer and end-offset view in sequence', flush=True)
        self.wfile.write(b'\x81\x02ok')
        self.client_frame(2, '最后'.encode())
        close = (1000).to_bytes(2, 'big') + b'done'
        self.client_frame(8, close)
        print('Received the browser close frame', flush=True)
        self.wfile.write(bytes([0x88, len(close)]) + close)
        self.server.completed.set()


class Loopback(ThreadingHTTPServer):
    accepted = 0

    def get_request(self):
        sock, addr = super().get_request()
        self.accepted += 1
        sock.settimeout(8)
        if self.tls:
            sock = self.tls.wrap_socket(sock, server_side=True)
        return sock, addr


@contextmanager
def site(tls=None, device_port=None):
    with Loopback(('127.0.0.1', 0), Conversation) as server:
        server.tls = tls
        server.completed = Event()
        scheme = 'https' if tls else 'http'
        server.origin = f'{scheme}://127.0.0.1:{device_port or server.server_port}'
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            # The Win32 --check-http runner accepts exactly this loopback path.
            yield server.server_port, server.origin + '/page'
            assert server.completed.wait(2), 'Missing text, binary, Blob or close frame'
            print('WebSocket origin, UTF-8, binary, Blob order and normal close verified', scheme, flush=True)
        finally:
            server.shutdown()


def check_socket_address(app, temp, env, tls):
    # The document always loads from the first address. Only the WebSocket
    # connects to the second listener, on the very same port.
    scheme = 'https' if tls else 'http'
    with Loopback(('127.0.0.1', 0), Conversation) as site_server, \
            Loopback(('127.0.0.2', site_server.server_port), Conversation) as peer:
        port = site_server.server_port
        peer.origin = f'{scheme}://127.0.0.1:{port}'
        peer.completed = Event()
        site_server.document = page.replace(b'location.host', f"'127.0.0.2:{port}'".encode())
        for server in (site_server, peer):
            server.tls = tls
            Thread(target=server.serve_forever, daemon=True).start()
        try:
            args = [app, '-d', '--title', '--timeout', '12', '--wait-ms', '3000',
                    '--tcp-only', '--allow-tcp-port', str(port), '--allow-ip', '127.0.0.1']
            def load(*extra):
                return subprocess.run([*args, *extra, peer.origin+'/page'], cwd=temp, env=env, timeout=30,
                                      capture_output=True, text=True)
            denied = load()
            assert denied.returncode == 0 and denied.stdout.strip() in ('Socket error', 'Close-1006-false'), denied
            assert 'Page --allow-ip rejected connection attempts:' in denied.stderr, denied
            assert site_server.accepted and not peer.accepted
            allowed = load('--allow-ip', '127.0.0.2')
            assert allowed.returncode == 0 and allowed.stdout == 'Mini-42\n', allowed
            assert peer.completed.wait(2) and peer.accepted == 1
            print('WebSocket IP denial before accept and explicit second address verified', scheme, flush=True)
        finally:
            peer.shutdown()
            site_server.shutdown()


def diagnose_linux(command, temp, env):
    # Keep the original failure, even if the diagnostic rerun succeeds.
    unpacked = Path('unpacked/mmb').resolve()
    if unpacked.exists():
        command = [unpacked, *command[1:]]
        print('Repeating the page on the same build before UPX', flush=True)
    trace = subprocess.run(['gdb', '-nx', '-batch', '-ex', 'set follow-fork-mode child',
                            '-ex', 'run', '-ex', 'bt 24',
                            '--args', *command], cwd=temp, env=env, timeout=40,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
    print(trace.stdout[-3000:], flush=True)
    symbols = [(int(address, 16), name) for address, _, name in
               (line.split(maxsplit=2) for line in Path('linux-symbols.txt').read_text(errors='replace').splitlines())]
    starts = [address for address, name in symbols]
    for line in re.findall(r'^#\d+\s+0x([a-fA-F0-9]+)', trace.stdout, re.M):
        address = int(line, 16)
        index = bisect_right(starts, address) - 1
        if index >= 0 and address - starts[index] < 65536:
            start, name = symbols[index]
            label = subprocess.check_output(['c++filt', name], text=True).strip()
            print(hex(address), label[:240], '+', hex(address - start), flush=True)


if __name__ == '__main__':
    app = Path(sys.argv[1]).resolve()
    windows = app.suffix.lower() == '.exe'
    with page_directory() as temp, TemporaryDirectory() as private:
        cert, key = Path(temp) / 'test.crt', Path(private) / 'test.key'
        split_addresses = not windows and '--tcp-only' in sys.argv[2:]
        names = 'IP:127.0.0.1,IP:127.0.0.2' if split_addresses else 'IP:127.0.0.1'
        subprocess.run(['openssl', 'req', '-x509', '-nodes', '-newkey', 'rsa:2048', '-keyout', key,
                        '-out', cert, '-days', '1', '-subj', '/CN=localhost',
                        '-addext', 'subjectAltName='+names], check=True, stderr=subprocess.PIPE)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        for context in (None, tls):
            with site(context) as (port, url):
                env = dict(os.environ, MMB_CA_FILE=str(cert), XDG_CONFIG_HOME=temp, LOCALAPPDATA=temp)
                args = ['--check-http'] if windows else ['-d', '--title', '--timeout', '12', '--wait-ms', '3000']
                if split_addresses:
                    args.extend(['--tcp-only', '--allow-tcp-port', str(port)])
                log = Path(temp) / 'gui-check.log'
                if windows:
                    log.unlink(missing_ok=True)
                result = subprocess.run([app, *args, url], cwd=temp, env=env, timeout=30,
                                        capture_output=True, text=True)
                print(result.stderr, end='', file=sys.stderr)
                if windows:
                    assert log.is_file(), ('No GUI check log', result)
                    print(log.read_text(errors='replace')[-1500:])
                elif result.returncode < 0 or 'Page worker terminated by signal' in result.stderr:
                    diagnose_linux([app, *args, url], temp, env)
                assert result.returncode == 0 and (windows or result.stdout.strip() == 'Mini-42'), result
            if split_addresses:
                check_socket_address(app, temp, env, context)
