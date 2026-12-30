"""Read a full-size selection across a Windows file lock or Android rotation."""
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from threading import Thread
from uploads import Receiver, payload


page = b"""<!doctype html><title>Read-loading</title>
<style>html{background:#df4422}input{position:fixed;inset:0;width:100%;height:100%;opacity:0}</style>
<input type=file><script>
const field = document.querySelector('input');
let keep, clicked=0, cancelled=0, events='', failed=false;
const fresh = location.pathname === '/fresh';
function displayRead(label) { if (!failed) document.title='Read-'+label; }
function error() { displayRead('error'); failed=true; fetch('/unexpected'); }
field.onclick=()=>displayRead('clicked-'+(++clicked));
field.oninput=()=>events+='i';
field.oncancel=()=>{
  if (events || field.files.length!==1 || field.files[0]!==keep) return error();
  displayRead('cancel-'+(++cancelled));
};
field.onchange=async()=>{
  const file=field.files[0];
  if (events!=='i' || keep || field.files.length!==1 ||
      file.name!==(fresh?'retry.bin':'slow.bin')) return error();
  events=''; keep=file;
  try {
    const reply=await fetch('/'+file.name,{method:'POST',body:file});
    if (!reply.ok) return error();
    displayRead('sent-'+file.name);
  } catch(e) { error(); }
};
onload=()=>displayRead('ready');
</script>"""


class SlowFiles(Receiver):
    def do_GET(self):
        if self.path == '/unexpected':
            self.server.seen.append('unexpected')
        self.reply(page if self.path in ('/start', '/fresh') else b'')

    def do_POST(self):
        self.connection.settimeout(15)
        length = int(self.headers.get('Content-Length', '-1'))
        expected = self.server.files.get(self.path[1:])
        valid = (expected is not None and length == len(expected)
                 and self.rfile.read(length) == expected)
        self.server.seen.append(self.path if valid else 'mismatch')
        print('Selected file', self.path, length, 'matches', valid, flush=True)
        self.reply(b'ok' if valid else b'bad body', 200 if valid else 400)


@contextmanager
def scenario(folder, reverse=None):
    # Distinct data across the 256 KiB chunk boundaries detects an incorrect
    # file pointer after a retry. Use the exact permitted aggregate size.
    block = bytes(range(251))
    large = (block*(16*1024*1024//len(block)+1))[:16*1024*1024]
    with ThreadingHTTPServer(('127.0.0.1', 0), SlowFiles) as server:
        server.files = {'slow.bin': large, 'retry.bin': payload}
        server.seen = []
        for name, data in server.files.items():
            (folder/name).write_bytes(data)
        port = server.server_port
        if reverse:
            reverse('reverse', 'tcp:8769', f'tcp:{port}')
            port = 8769
        else:
            (folder/'blocked.bin').write_bytes(large[:1024*1024]+b'other')
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f'http://127.0.0.1:{port}', server.seen
        finally:
            server.shutdown()


@contextmanager
def locked(path):
    import ctypes as ct
    from ctypes import wintypes as wt
    import msvcrt
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    for method in (kernel.LockFile, kernel.UnlockFile):
        method.argtypes = [wt.HANDLE, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD]
        method.restype = wt.BOOL
    # Do not conflict with the browser's read-only sharing mode. Block just
    # one byte in the third chunk, after two successful reads.
    with path.open('rb') as file:
        args = (msvcrt.get_osfhandle(file.fileno()), 512*1024+19, 0, 1, 0)
        if not kernel.LockFile(*args):
            raise ct.WinError(ct.get_last_error())
        try:
            yield
        finally:
            if not kernel.UnlockFile(*args):
                raise ct.WinError(ct.get_last_error())
