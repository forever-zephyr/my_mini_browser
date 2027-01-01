"""UI smoke check on the fresh Actions AVD only. No device discovery."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
from urllib.parse import parse_qs
import os
import re
import ssl
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from android_crashes import describe_faults, native_reports
from android_install import install_development, prepare_profile_checks
import webapp
import viewport

if os.getenv('GITHUB_ACTIONS') != 'true' or os.getenv('ANDROID_SERIAL') != 'emulator-5554':
    raise SystemExit('This check needs the disposable Actions emulator')
package = 'org.minibrowser.mmb.dev'
keyboard = 'org.minibrowser.mmb.testime'


def adb(*args, check=True, capture_errors=False):
    return subprocess.run(['adb', '-s', 'emulator-5554', *args], check=check,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE if capture_errors else None,
                          text=True, timeout=60).stdout.strip()


def system_root_files():
    files = adb('shell', 'ls', '-A', '/data/user/0/'+package+'/files').splitlines()
    remaining = sorted({'roots.pem', 'roots.tmp'}.intersection(files))
    print('On-disk copies of system roots', remaining, flush=True)
    return remaining


def document_grants(stage, *, reading=False, writing=False):
    # The clean AVD has no pre-existing browser grants. Ask only for this
    # package and never print the URIs, filenames or the rest of the dump.
    end = monotonic()+6
    while True:
        state = adb('shell', 'dumpsys', 'activity', '-p', package, 'permissions')
        assert 'ACTIVITY MANAGER URI PERMISSIONS' in state
        modes = re.findall(r'\bmode=0x([0-9a-f]+) owned=0x([0-9a-f]+) global=0x([0-9a-f]+) '
                           r'persistable=0x[0-9a-f]+ persisted=0x([0-9a-f]+)', state)
        if reading or writing:
            mode = '1' if reading else '2'
            if modes == [(mode, mode, '0', '0')] and 'targetPkg='+package in state:
                break
        elif not modes and '(nothing)' in state and 'UriPermission{' not in state:
            break
        if monotonic() > end:
            raise AssertionError(('Unexpected browser URI permissions', stage, modes))
        sleep(.2)
    print('Browser URI permissions', stage, 'read-only' if reading else 'write-only' if writing else 'none', flush=True)


def find(label, timeout=60, *, picker=False, button=False, ime=False, field=None, stop=None):
    deadline = monotonic() + timeout
    texts = []
    while monotonic() < deadline:
        if not adb('shell', 'pidof', package, check=False):
            raise RuntimeError('Browser process exited')
        tag = 'displays' if ime else 'hierarchy'
        dump = adb('exec-out', 'uiautomator', 'dump', *(['--windows'] if ime else []), '/dev/tty', check=False)
        start, end = '<'+tag, '</'+tag+'>'
        if start in dump and end in dump:
            root = ET.fromstring(dump[dump.index(start):dump.index(end) + len(end)])
            allowed = {'com.android.documentsui', 'com.google.android.documentsui'} if picker else {package}
            if ime:
                allowed = {keyboard}
            nodes = [n for n in root.iter('node') if n.get('package') in allowed]
            if field is not None:
                edits = [n for n in nodes if n.get('class') == 'android.widget.EditText']
                if len(edits) == 3 and edits[2].get('password') == 'true':
                    return edits[field]
                sleep(.5)
                continue
            texts = [n.get('text') for n in nodes]
            if stop and any(stop in value for value in texts if value):
                raise RuntimeError(('Page reported a stalled step', texts))
            for node in nodes:
                if button:
                    if (node.get('class') == 'android.widget.Button'
                            and label in (node.get('text'), node.get('content-desc'))
                            and node.get('enabled') == 'true'):
                        return node
                    continue
                if picker and label == 'Save':
                    if node.get('text','').casefold()=='save' and node.get('enabled')=='true':
                        return node
                    continue
                if picker and label == 'Open':
                    if node.get('text', '').casefold() in ('open', 'select') and node.get('enabled') == 'true':
                        return node
                    continue
                if label in node.get('text', '') or label in (node.get('content-desc'), node.get('class')):
                    if label.startswith('http') and node.get('class') == 'android.widget.EditText':
                        continue  # The address field does not prove a bookmark exists.
                    return node
        sleep(1)
    raise RuntimeError((label, texts))


def center(node):
    x, y, r, b = map(int, re.findall(r'\d+', node.get('bounds')))
    return (x+r)//2, (y+b)//2


def tap(node):
    x, y = center(node)
    adb('shell', 'input', 'tap', str(x), str(y))


def type_address(url):
    field = 'android.widget.EditText'
    tap(find(field))
    assert find(field, 10).get('focused') == 'true', 'Address did not receive focus'
    for attempt in range(3):
        if attempt:
            adb('shell', 'input', 'keycombination', 'KEYCODE_CTRL_LEFT', 'KEYCODE_A')
            sleep(0.3)
        adb('shell', 'input', 'text', url)
        actual = find(field, 10).get('text')
        if actual == url:
            return
        print('AVD address injection mismatch', attempt+1, repr(actual), flush=True)
    raise RuntimeError(('Address input failed', url, actual))


def visit(url):
    type_address(url)
    # "访问失败" in the heading is not the go button.
    tap(find('访问', button=True))


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/taps':
            body = b'''<!doctype html><style>body{margin:0;height:100vh;user-select:none}</style>
                <script>
                let events = "";
                for (const [type, name] of Object.entries({mousedown:"d", mouseup:"u", click:"c", dblclick:"b"}))
                  document.addEventListener(type, e => {
                    events += name+e.detail;
                    document.title = "Taps-"+events;
                  });
                onload = () => document.title = "Taps-ready";
                </script>'''
        elif self.path == '/rotate':
            self.server.rotations += 1
            body = b'''<!doctype html><meta charset=utf-8><style>
              html,body{margin:0;height:100%;background:#df4422}</style>
              <script>let n=0; document.title='Session-0';
              document.onclick=()=>document.title='Session-'+(++n);</script>'''
        elif self.path == '/heap':
            self.server.heap_visits += 1
            body = b'''<!doctype html><meta charset=utf-8><title>Heap-ready</title>
                <style>html{background:#df4422}</style><input id="field">
                <script>
                const field = document.querySelector('input');
                const live = new Uint32Array(16384).fill(42);
                let round = 0, work = null;
                document.onclick = () => {
                  if (work || field.value !== 'x'.repeat(round) ||
                      !live.every(x => x === 42)) {
                    document.title = 'Heap-lost';
                    return;
                  }
                  ++round;
                  field.value += 'x';
                  work = Array.from({length:3}, (_, i) => new Array(1048576).fill(i + 0.25));
                  document.title = 'Heap-live-' + round;
                };
                document.addEventListener('visibilitychange', () => {
                  if (document.hidden && work) {
                    if (!work.every((a,i) => a.length === 1048576 && a[1048575] === i + 0.25)) {
                      document.title = 'Heap-lost';
                      return;
                    }
                    work = null;
                    document.title = 'Heap-rest-' + round;
                    fetch('/dropped/' + round);
                  } else if (!document.hidden && round) {
                    document.title = !work && field.value === 'x'.repeat(round) &&
                        live.every(x => x === 42) ? 'Heap-back-' + round : 'Heap-lost';
                  }
                });
                </script>'''
        elif self.path in ('/dropped/1', '/dropped/2', '/dropped/3', '/dropped/4'):
            self.server.dropped[int(self.path[-1])].set()
            self.send_response(204)
            self.end_headers()
            return
        elif self.path in ('/image/1', '/image/2'):
            self.server.image_visits.append(self.path)
            n = self.path[-1]
            base = '#df4422' if n == '1' else '#008877'
            body = f'''<!doctype html><meta charset=utf-8>
                <style>html{{background:{base}}}#patch{{position:fixed;inset:30%}}</style>
                <title>Image-{n}-0</title><input id="draft" type="text"><div id="patch"></div>
                <script>
                  let clicks=0;
                  document.onclick=()=>{{
                    const field=document.getElementById('draft');
                    if(field.value!=='x'.repeat(clicks)) {{document.title='Draft-lost';return;}}
                    field.value+='x';
                    document.getElementById('patch').style.background=++clicks%2?'#264bda':'#f5b213';
                    document.title='Image-{n}-'+clicks;
                  }};
                </script>'''.encode()
        elif self.path == '/loading-recovery' and hasattr(self.server, 'load_requests'):
            self.server.load_requests.append('document')
            body = b'<!doctype html><title>Loading-script</title><script src="/held.js"></script>'
        elif self.path == '/held.js' and hasattr(self.server, 'load_requests'):
            self.server.load_requests.append('script')
            if not self.server.script_started.is_set():
                # No response before the page service exits. The replacement
                # must make a new request, only after the user confirms.
                self.server.script_started.set()
                self.server.close_script.wait(90)
                return
            body = b'document.title="Script-loaded"'
            self.send_response(200)
            self.send_header('Content-Type', 'application/javascript')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        elif self.path == '/recover':
            self.server.recoveries += 1
            body = f"<!doctype html><script>document.title='Visit-'+{self.server.recoveries}</script>".encode()
            if hasattr(self.server, 'frames'):
                body += b'''<style>html{background:#df4422}</style><script>
                    requestAnimationFrame(() => fetch('/frame/'+document.title+'/'+document.visibilityState));
                </script>'''
        elif self.path.startswith('/frame/') and hasattr(self.server, 'frames'):
            self.server.frames.append(self.path)
            self.send_response(204)
            self.end_headers()
            return
        elif re.fullmatch(r'/tab/[123]', self.path):
            self.server.tab_visits.append(self.path)
            title = f'Tab-{self.path[-1]}-visit-{self.server.tab_visits.count(self.path)}'
            body = f'<!doctype html><title>{title}</title><p>{title}</p>'.encode()
            if title == 'Tab-2-visit-1':
                body = b'''<!doctype html><title>Checking draft</title><script>
                    localStorage.setItem("draft", "saved");
                    sessionStorage.setItem("temporary", "open");
                    document.title = localStorage.getItem("draft") === "saved" &&
                        sessionStorage.getItem("temporary") === "open"
                        ? "Tab-2-visit-1" : "Storage-error-initial";
                </script>'''
            elif title == 'Tab-2-visit-2':
                body = b'''<!doctype html><title>Checking draft</title><script>
                    document.title = localStorage.getItem("draft") === "saved" &&
                        sessionStorage.getItem("temporary") === null
                        ? "Tab-2-visit-2" : "Storage-error-revisit";
                    async function waitForDialog(path) {
                        for (;;) {
                            const reply = await fetch(path, {cache:"no-store"});
                            if (reply.status === 204) return;
                            if (reply.status !== 202) throw Error("Unexpected dialog response");
                        }
                    }
                    (async () => {
                        await waitForDialog("/wait-for-confirmation");
                        history.pushState({}, "", "/kept");
                        document.title = "Moved-while-confirming";
                        await fetch("/moved");
                        await waitForDialog("/wait-for-reload");
                        location.reload();
                    })();
                </script>'''
        elif self.path in ('/wait-for-confirmation', '/wait-for-reload'):
            # Do not hold a network request across an entire page startup.
            gate = self.server.confirming if self.path == '/wait-for-confirmation' else self.server.reload_now
            self.send_response(204 if gate.wait(2) else 202)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        elif self.path == '/moved':
            self.server.moved.set()
            body = b'ok'
        elif self.path == '/kept':
            self.server.tab_visits.append(self.path)
            body = b'''<!doctype html><title>Reloaded-in-background</title>
                <style>html{background:#df4422}</style><input id="draft">
                <script>
                const draft = document.getElementById("draft");
                draft.value = "new document";
                document.onclick = () => {
                    document.title = draft.value === "new document" ? "Draft-retained" : "Draft-lost";
                };
                window.onload = () => fetch("/reloaded");
                </script>'''
        elif self.path == '/reloaded':
            self.server.reloaded.set()
            body = b'ok'
        elif self.path in ('/pinch', '/pinch?next'):
            self.server.pinch_visits += 1
            # Capture the first scale before the body or any layout reads.
            body = b'''<!doctype html><meta charset=utf-8>
              <script>const v=window.visualViewport, initialScale=v.scale;</script>
              <style>body{margin:0;background:#008877}
                #hit{position:absolute;left:47vw;top:50vh;width:5vw;height:6vh;background:#df4422}
              </style><div id="hit"></div>
              <script>
                let taps=0,hits=0,timer;
                function report(){
                  const state=[v.scale*1000,v.width,v.height,v.pageLeft,v.pageTop,taps,hits];
                  if(location.search)state.push(initialScale*1000);
                  document.title=(location.search?'NextLens-':'Lens-')+state.map(Math.round).join('-');
                }
                function moved(){
                  document.title='Changing';
                  clearTimeout(timer);timer=setTimeout(report,250);
                }
                v.onresize=v.onscroll=window.onresize=window.onscroll=moved;
                document.onclick=e=>{
                  ++taps;
                  if(e.target.id==='hit'){++hits;history.pushState(null,'','#zoomed')}
                  report();
                };
                window.onpopstate=moved;
                report();
              </script>'''
        elif self.path.startswith('/motion?'):
            samples = tuple(map(int, self.path.split('?', 1)[1].split(',')))
            self.server.motion[len(samples)] = samples
            self.send_response(204)
            self.end_headers()
            return
        elif self.path in ('/scroll', '/scroll?second'):
            self.server.scroll_visits += 1
            body = b'''<!doctype html><meta charset=utf-8>
              <style>
                body{margin:0;height:50000px;background:#008877}
                #mark{position:absolute;top:65vh;height:40vh;width:100%;background:#df4422}
                #box{position:fixed;inset:0 auto 0 0;width:44vw;overflow:auto;overscroll-behavior:contain}
                #box div{width:8000px;height:50000px;background:repeating-linear-gradient(45deg,#abc,#abc 20px,#def 20px,#def 40px)}
              </style><div id="mark"></div><div id="box"><div></div></div>
              <script>
                const pane=document.querySelector('#box'), view=window.visualViewport;
                const samples=[];
                let timer, hits=0;
                function report(){
                  if(!location.search && samples.length) fetch('/motion?'+samples.join(','));
                  document.title=['Still',view.width,view.height,view.pageTop,pane.scrollLeft,
                    pane.scrollTop,hits,samples.length].map(v=>typeof v==="number"?Math.round(v):v).join('-');
                }
                function moved(){
                  samples.push(Math.round(performance.now()));
                  if(!timer) document.title='Moving';
                  clearTimeout(timer);timer=setTimeout(()=>{timer=null;report()},300);
                }
                window.onscroll=pane.onscroll=view.onscroll=moved;
                document.onclick=()=>{++hits;report()};
                window.onresize=view.onresize=report;
                report();
              </script>'''
        elif self.path == '/page':
            self.server.seen = True
            body = (b'<!doctype html><style>html{background:#008877}body{height:400vh}</style><p>Mobile</p>'
                    b'<script>document.title="Android-"+(6*7);'
                    b'let count=48;document.onclick=()=>{document.title="Touch-"+(++count)};'
                    b'onscroll=()=>{if(scrollY>0)document.title="Scrolled-OK"}</script>')
        elif self.path in ('/clipboard', '/private-input', '/shortcuts'):
            import android_clipboard
            body = {'/clipboard': android_clipboard.page, '/private-input': android_clipboard.password,
                    '/shortcuts': android_clipboard.shortcuts}[self.path]
        elif self.path == '/keyorder':
            body = '''<!doctype html><meta charset=utf-8><title>Form-ready</title>
              <form action="/submit"><input name="q" id="field" autocomplete="off"
              style="position:fixed;left:5vw;top:20vh;width:90vw;height:55vh"></form>
              <script>
                const field=document.getElementById('field');
                const expected=[['input','a🚀中b',5,5]];
                let old='a🚀中b';
                for(let i=0;i<12;i++) {
                  expected.push(['ctrl',old,5,5], ['up65',old,0,5]);
                  for(let n=1;n<=5;n++) expected.push(['input','river'.slice(0,n),n,n]);
                  expected.push(['shift','river',5,5], ['up37','river',4,5], ['input','riveX',5,5]);
                  old='riveX';
                }
                expected.push(['ctrl',old,5,5], ['up65',old,0,5], ['input','测试42',4,4]);
                let n=0, failed=false;
                function record(event) {
                  if(failed) return;
                  const step=expected[n++];
                  const a=field.selectionStart, b=field.selectionEnd;
                  if(!step || event!==step[0] || field.value!==step[1] || a!==step[2] || b!==step[3]) {
                    failed=true;
                    document.title='Order-error-'+n+'-'+event+'-'+field.value.length+'-'+a+'-'+b;
                  } else if(n===1 || n===expected.length) document.title='Order-'+n+'-end';
                }
                field.onfocus=()=>document.title='Field-focused';
                field.onkeydown=e=>record(e.ctrlKey && e.keyCode===65?'ctrl':
                                           e.shiftKey && e.keyCode===37?'shift':'other');
                field.onkeyup=e=>record('up'+e.keyCode);
                field.oninput=()=>record('input');
              </script>'''.encode()
        elif self.path == '/selection':
            body = '''<!doctype html><meta charset=utf-8><title>Form-ready</title>
              <form action="/submit"><input name="q" id="field" autocomplete="off"
              style="position:fixed;left:5vw;top:20vh;width:90vw;height:55vh"></form>
              <input id="second" autocomplete="off" value="a🚀b">
              <script>
                const field=document.getElementById('field');
                const other=document.getElementById('second');
                let shortcuts=0, arrows=0;
                function report() {
                  if (!field.value || document.activeElement!==field) return;
                  document.title=['Sel',field.value.replaceAll('🚀','R'),field.selectionStart,
                    field.selectionEnd,shortcuts,arrows].join('-')+'-end';
                }
                field.onfocus=()=>document.title='Field-focused';
                field.onkeydown=e=>{
                  if (field.value==='测试42' && e.keyCode===36) {
                    e.preventDefault();
                    other.setSelectionRange(1,3);
                    other.focus();
                    document.title='Second-'+other.selectionStart+'-'+other.selectionEnd+'-end';
                    return;
                  }
                  if(e.ctrlKey && e.keyCode===65 && ++shortcuts===2) e.preventDefault();
                  if(e.shiftKey && [37,39].includes(e.keyCode)) ++arrows;
                };
                other.oninput=()=>document.title='Second-'+other.value+'-end';
                other.onkeydown=e=>{
                  if(e.keyCode===35) {
                    e.preventDefault();
                    field.focus();
                    report();
                  }
                };
                field.onkeyup=field.oninput=document.onselectionchange=report;
              </script>'''.encode()
        elif self.path == '/form':
            body = b'''<!doctype html><meta charset=utf-8><title>Form-ready</title>
            <form action="/submit"><input name="q" id="field" autocomplete="off"
            style="position:fixed;left:5vw;top:20vh;width:90vw;height:55vh"
            onfocus="document.title='Field-focused'"
            oninput="document.title='Typed-'+this.value.replace(/[\\u{10000}-\\u{10ffff}]/gu,
                c=>'+'+c.codePointAt(0).toString(16))+'-end'"></form>'''
        elif self.path.startswith('/submit?'):
            value = parse_qs(self.path.split('?', 1)[1]).get('q')
            if value not in (['mmb42'], ['测试42']):
                return self.send_error(422)
            self.server.submitted = value[0]
            body = '<!doctype html><meta charset=utf-8><title>已提交-42</title>'.encode()
        elif self.path == '/pick-during-save':
            body = b'''<!doctype html><title>Concurrent-ready</title>
            <style>html{background:#df4422}input{position:fixed;inset:0;opacity:0;width:100%;height:100%}</style>
            <input type=file><script>
            document.querySelector("input").onchange=async function(){
                const data=new Uint8Array(await this.files[0].arrayBuffer());
                document.title=this.files.length===1 && data.length===131072 &&
                    data.every((byte,i)=>byte===(i%256))?'Concurrent-read':'Concurrent-error';
            };</script>'''
        elif self.path in ('/attachment', '/attachment-max', '/attachment-over'):
            body = bytes(range(256))*(512 if self.path == '/attachment' else 65536)
            if self.path == '/attachment-over':
                body += b'!'
            self.send_response(200)
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Content-Disposition','attachment; filename="from-server.bin"')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


pids = set()


def start():
    # Each caller also waits for the expected visible title on cold or warm start.
    print(adb('shell', 'am', 'start', '-n', package+'/.Browser'), flush=True)
    deadline = monotonic() + 30
    while monotonic() < deadline:
        current = adb('shell', 'pidof', package, check=False).split()
        if current:
            pids.update(current)
            return
        sleep(.3)
    events = adb('logcat', '-d', '-b', 'events', '-t', '600', check=False)
    for event in events.splitlines():
        if package in event:
            print(event, flush=True)
    raise RuntimeError('Browser process did not start')


def verify_saved_file(name, expected):
    for _ in range(15):
        saved = subprocess.run(['adb', '-s', 'emulator-5554', 'exec-out', 'cat',
                                '/sdcard/Download/' + name], capture_output=True, timeout=15)
        if saved.returncode == 0 and saved.stdout == expected:
            return
        sleep(1)
    raise RuntimeError(('File picker did not write expected bytes', name, len(saved.stdout)))


def save_offer(name, *, rotate=False):
    tap(find('选择保存位置', button=True))
    find(name, 30, picker=True)
    if rotate:
        adb('shell', 'wm', 'user-rotation', 'lock', '1')
        screen(True, painted=False)
        find(name, 30, picker=True)
    tap(find('Save', 25, picker=True))
    find('菜单', 25)


def attachment_checks():
    initial = processes()
    base = 'http://127.0.0.1:8765/attachment'
    visit(base)
    find('131072 字节', 25)
    tap(find('放弃', button=True))
    visit(base)
    find('131072 字节', 25)
    tap(find('选择保存位置', button=True))
    find('download.bin', 30, picker=True)
    adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
    find('菜单', 25)
    assert adb('shell', 'test ! -e /sdcard/Download/download.bin && echo absent') == 'absent'
    print('Android attachment rejected and picker cancelled without a file', flush=True)
    visit(base+'-over')
    find('16 MiB', 40)
    visit(base+'-max')
    find('16777216 字节', 45)
    save_offer('download.bin', rotate=True)
    verify_saved_file('download.bin', bytes(range(256))*65536)
    document_grants('saved attachment')
    assert processes() == initial, (processes(), initial)
    adb('shell', 'wm', 'user-rotation', 'lock', '0')
    screen(False, painted=False)
    visit('http://127.0.0.1:8765/page')
    find('Android-42')
    assert processes() == initial
    print('Android ordinary APK rejected oversize and saved all 16777216 bytes across picker rotation', flush=True)


def transfer_checks():
    before = processes()
    expected = bytes(range(256))*512

    def select_download(label):
        try:
            selected = find(label, 5, picker=True)
        except RuntimeError:
            tap(find('Show roots', 6, picker=True))
            tap(find('Downloads', 6, picker=True))
            selected = find(label, 8, picker=True)
        tap(selected)

    cases = ('normal', 'short', 'extra', 'negative-ack', 'held-open', 'no-ack', 'recovered', 'exit')
    for number, case in enumerate(cases, 1):
        visit('http://127.0.0.1:8765/attachment')
        find('131072 字节', 25)
        name = f'transfer-{number}.bin'
        save_offer(name)
        if case == 'held-open':
            # Read the first successful download while another page transfer
            # is still pending. Neither operation should keep the other's grant.
            document_grants('waiting for attachment', writing=True)
            visit('http://127.0.0.1:8765/pick-during-save')
            find('Concurrent-ready', 15)
            adb('shell', 'input', 'tap', *screen(False))
            tap(find('选择文件', 10, button=True))
            select_download('transfer-1')
            find('Concurrent-read', 12, stop='Concurrent-error')
            document_grants('upload finished during attachment', writing=True)
            assert processes() == before
        if case == 'no-ack':
            # The previous timed-out save left an empty file in Downloads.
            # Read it as an invalid CA while the file executor still waits
            # for the next attachment. Only the writer's grant may survive.
            document_grants('waiting for attachment acknowledgement', writing=True)
            tap(find('菜单'))
            tap(find('推送到 WebDAV'))
            tap(find('选择 CA 证书', button=True))
            select_download('transfer-5')
            find('无法使用此证书', 10)
            document_grants('CA rejected during attachment', writing=True)
            tap(find('返回', button=True))
            tap(find('取消', button=True))
            assert processes() == before
        timeout = case in ('held-open', 'no-ack')
        deadline = monotonic()+(60 if timeout else 15)
        while True:
            log = adb('logcat', '-d', 'MiniBrowser:I', '*:S')
            channel = re.findall(rf'Test attachment channel {number} pipe=(true|false) t=(\d+)', log)
            results = [(s, int(t)) for s, t in re.findall(r'Test save result (附件[^\r\n]+) t=(\d+)', log)
                       if channel and int(t) >= int(channel[0][1])]
            if results or monotonic() > deadline:
                break
            sleep(1 if timeout else .3)
        print('Attachment delivery', number, case, 'pipe', channel, 'results', results, flush=True)
        assert len(channel) == 1 and channel[0][0] == 'true', 'Page service must receive a pipe'
        success = case in ('normal', 'recovered')
        assert len(results) == 1
        message, reported = results[0]
        assert message.startswith('附件已保存' if success else '附件保存失败')
        if timeout:
            elapsed = reported-int(channel[0][1])
            assert 42000 <= elapsed < 52000, (case, elapsed)
            print('Android attachment timeout in ms', case, elapsed, flush=True)
        assert adb('shell', f'test -f /sdcard/Download/{name} && echo created') == 'created'
        verify_saved_file(name, expected if success else b'')
        document_grants('attachment '+case)
        if case == 'exit':
            find('页面已退出', 15)
            assert processes()['host'] == before['host']
        else:
            assert processes() == before
    print('Android transfer verified', cases, flush=True)


def profile_round_trip():
    adb('shell', 'am', 'force-stop', package)
    start()
    find('·  Mini Browser', 100)
    tap(find('菜单'))
    tap(find('缩放 · 100%'))
    tap(find('125'))
    tap(find('菜单'))
    find('缩放 · 125%')
    tap(find('导出配置到文件'))
    find('profile.mmb', 30, picker=True)
    tap(find('Save', 25, picker=True))
    find('菜单', 25)
    expected = b'MMB/1\nhome=\nzoom=125\nbookmark=http://127.0.0.1:8765/page\n'
    verify_saved_file('profile.mmb', expected)
    document_grants('exported profile')
    print('Android system picker exported the exact bookmark and zoom profile', flush=True)

    # This workflow installed the app on a fresh, dedicated Actions AVD.
    # Reinstall the exact same APK with fresh private storage. A pm clear
    # followed by an immediate start can race task removal on this API 34 AVD.
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
    assert 'Success' in adb('uninstall', package)
    verify_saved_file('profile.mmb', expected)
    install_development(adb)
    start()
    find('·  Mini Browser', 100)
    tap(find('菜单'))
    find('缩放 · 100%')
    tap(find('从文件导入配置'))
    # The same word is also part of the explanatory paragraph.
    tap(find('继续', button=True))
    try:
        document = find('profile.mmb', 9, picker=True)
    except RuntimeError:
        # Some DocumentsUI versions open an empty Recent view after reinstall.
        tap(find('Show roots', 10, picker=True))
        tap(find('Downloads', 10, picker=True))
        document = find('profile.mmb', 20, picker=True)
    tap(document)
    tap(find('菜单', 30))
    find('缩放 · 125%')
    document_grants('imported profile')
    adb('shell', 'am', 'force-stop', package)
    start()
    find('·  Mini Browser', 100)
    tap(find('菜单'))
    find('缩放 · 125%')
    tap(find('打开或删除书签'))
    tap(find('http://127.0.0.1:8765/page'))
    tap(find('访问'))
    find('Android-42')
    print('Imported profile survived restart and reopened the restored bookmark', flush=True)


def screen(landscape, *, painted=True, sample=None, expected=(223, 68, 34)):
    # Only this ephemeral Actions AVD is captured. Retain no image. Check the
    # actual composited pixel independently of the browser's title callback.
    end = monotonic() + 24
    while monotonic() < end:
        data = subprocess.run(['adb', '-s', 'emulator-5554', 'exec-out', 'screencap'],
                              check=True, stdout=subprocess.PIPE, timeout=25).stdout
        width, height, fmt = struct.unpack_from('<III', data)
        header = len(data) - width*height*4
        assert fmt in (1, 2) and header in (12, 16), (width, height, fmt, header)
        x, y = sample or (width//2, height//2)
        rgb = struct.unpack_from('3B', data, header+4*(y*width+x))
        if (width > height) == landscape and (not painted or
                all(abs(a-b) <= 3 for a,b in zip(rgb, expected))):
            return str(x), str(y)
        sleep(.45)
    raise RuntimeError(('Screen did not match orientation and page color', width, height, rgb, expected))


def processes():
    result = {}
    for name in ['host', 'page0', 'page1', 'page2', 'page3']:
        process = package if name == 'host' else package + ':' + name
        pid = adb('shell', 'pidof', process, check=False)
        if pid:
            assert pid.isdigit() and int(pid) > 1 and pid not in result.values(), (name, pid)
            result[name] = pid
            pids.add(pid)
    return result


def page_workers(host, *slots):
    deadline = monotonic()+20
    while True:
        current = processes()
        assert current.get('host') == host, current
        # A page can exit before its peers have noticed EOF.
        kinds = ('PageCookies', 'PageStorage')
        files = adb('shell', f'grep -H -x -e PageCookies -e PageStorage /proc/{host}/task/*/comm 2>/dev/null',
                    check=False)
        ids = {(kind, Path(path).parent.name) for path, kind in
               (line.rsplit(':', 1) for line in files.splitlines())}
        assert all(kind in kinds and tid.isdigit() for kind, tid in ids)
        if set(current) == {'host', *slots} and all(
                sum(kind == name for kind, _ in ids) == len(slots) for name in kinds):
            print('Android cookie and storage workers', sorted(ids), 'for', current, flush=True)
            return ids, current
        assert monotonic() < deadline, (slots, current, ids)
        sleep(.3)


def report_tab_memory(label, current, samples, swapped):
    # Only inspect numeric descriptor counts for the two retained processes.
    fds = {}
    for name in ('host', 'page0'):
        entries = adb('shell', 'ls', '-1', f'/proc/{current[name]}/fd').splitlines()
        assert entries and all(entry.isdigit() for entry in entries)
        fds[name] = len(entries)
    combined = sum(samples.values())
    swap = sum(swapped.values()) if swapped.keys() == samples.keys() else None
    resident = combined - swap if swap is not None else None
    print('AVD retained process descriptors', label, fds, flush=True)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as report:
        if label == 'baseline':
            print('### Android 14 模拟器多页采样\n', file=report)
            print('PSS 单位为 KiB，合计含换出量。无法按比例区分时保留合计。\n', file=report)
            print('| 阶段 | 常驻 | 换出 | 合计 | 主进程合计 | 首页合计 | 主进程 FD | 首页 FD |', file=report)
            print('| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |', file=report)
        row = (label, resident, swap, combined, samples['host'], samples['page0'], fds['host'], fds['page0'])
        print('| ' + ' | '.join('—' if value is None else str(value) for value in row) + ' |', file=report)


def memory(label, *, allocated=None, expected=None):
    current = processes()
    if expected is None:
        expected = 5 if label.startswith('four') else 2
    assert len(current) == expected and 'host' in current, (label, current)
    samples = {}
    totals = {}
    swapped = {}
    for name, pid in current.items():
        report = adb('shell', 'dumpsys', 'meminfo', pid)
        match = re.search(r'TOTAL PSS:\s*(\d+)', report)
        assert match, ('Missing process memory snapshot', name, pid)
        samples[name] = int(match[1])
        if allocated is not None:
            # In API 34's top table the last three columns are heap size,
            # allocation and free space. The earlier PSS columns include swap.
            rows = [line.split()[2:] for line in report.split('App Summary', 1)[0].splitlines()
                    if line.split()[:2] == ['Native', 'Heap']]
            assert len(rows) == 1 and len(rows[0]) == 8, (name, rows)
            size, used, free = map(int, rows[0][-3:])
            assert 0 < used <= size and 0 <= free <= size, (name, rows)
            allocated[name] = used
        # Android 14 Debug.MemoryInfo.getTotalPss() includes SwapPss.
        # Raw "TOTAL SWAP (KB)" is not proportional and cannot be subtracted.
        swap = re.search(r'TOTAL SWAP PSS:\s*(\d+)', report)
        if swap:
            swapped[name] = int(swap[1])
            assert 0 <= swapped[name] <= samples[name]
        if os.getenv('MMB_UI_SUITE') == 'memory':
            # API 34 App Summary reports the PSS column before RSS. Keep
            # categories separate from the allocation sizes in the top table.
            summary = report.split('App Summary', 1)[-1].split('TOTAL PSS:', 1)[0]
            amounts = dict(re.findall(r'^\s*(Java Heap|Native Heap|Code|Stack|Graphics|Private Other|System):\s+(\d+)', summary, re.M))
            assert len(amounts) == 7, ('Missing memory categories', label, name, summary)
            print('AVD app summary KiB', label, name, amounts, flush=True)
            for category, amount in amounts.items():
                totals[category] = totals.get(category, 0) + int(amount)
            if name == 'page0' or name == 'page3':
                # Numeric allocation rows only, never the system-wide report.
                for line in report.split('App Summary', 1)[0].splitlines():
                    if re.match(r'^\s*[A-Za-z.][ A-Za-z0-9.\-]+?\s+\d+\s+\d+', line):
                        print('AVD allocation', label, name, ' '.join(line.split()), flush=True)
    if os.getenv('MMB_UI_SUITE') in ('stability', 'endurance'):
        report_tab_memory(label, current, samples, swapped)
    assert processes() == current, 'A page exited during sampling'
    if totals:
        print('AVD app totals KiB', label, totals, flush=True)
    if swapped.keys() == samples.keys():
        resident = {name: size - swapped[name] for name, size in samples.items()}
        print('AVD resident PSS KiB', label, sum(resident.values()), resident, flush=True)
        print('AVD swap PSS KiB', label, sum(swapped.values()), swapped, flush=True)
    else:
        print('AVD proportional swap unavailable', label, flush=True)
    print('AVD combined PSS KiB', label, sum(samples.values()), samples, flush=True)
    return sum(samples.values())


def two_taps(x, y, gap=220, dx=0, cancel=False, drag=0):
    result = adb('shell', 'am', 'instrument', '-w', '-e', 'mode', 'taps',
                 '-e', 'x', str(x), '-e', 'from', str(y), '-e', 'to', str(y),
                 '-e', 'gap', str(gap), '-e', 'dx', str(dx), '-e', 'cancel', str(cancel).lower(),
                 '-e', 'drag', str(drag), keyboard+'/.TestSwipe')
    assert 'INSTRUMENTATION_CODE: -1' in result, result


def double_tap_page():
    x, y = map(int, screen(False, painted=False))
    single = 'd1u1c1'
    for label, gap, dx, cancel, drag, expected in (
            ('pair', 220, 0, False, 0, single+'d2u2c2b2'),
            ('timeout', 460, 0, False, 0, single*2),
            ('distance', 110, x//2, False, 0, single*2),
            ('cancel', 140, 0, True, 0, single),
            ('drag', 140, 0, False, -160, single)):
        visit('http://127.0.0.1:8765/taps')
        find('Taps-ready')
        two_taps(x, y, gap, dx, cancel, drag)
        # The title can arrive in batches. Wait for the expected suffix
        # and sample again after an idle interval to catch duplicate clicks.
        find('Taps-'+expected, 20)
        sleep(.4)
        title = find('Taps-d', 10).get('text').split('Taps-', 1)[1]
        print('Android taps', label, gap, dx, title, flush=True)
        assert title == expected, (label, expected, title)


def pinch_page(server):
    assert 'Success' in adb('install', '--no-streaming', os.path.join(os.environ['RUNNER_TEMP'], 'keyboard.apk'))
    server.pinch_visits = 0
    url = 'http://127.0.0.1:8765/pinch'
    visit(url)

    def read(label, *, next_document=False):
        marker = 'NextLens-' if next_document else 'Lens-'
        title = find('·  '+marker, 35).get('text')
        state = tuple(map(int, title.split(marker, 1)[1].split('-')))
        fields = 'scale/1000, width, height, left, top, taps, hits'
        print(label, fields+(', initial scale/1000' if next_document else ''), state, flush=True)
        return state

    initial = read('Original')
    scale, w, h, left, top, taps, hits = initial
    assert scale == 1000 and left == top == taps == hits == 0, initial
    # The 48 dp visit button is centered inside a 56 dp toolbar. The
    # navigation buttons fill the lower toolbar down to the bottom inset.
    _, a, _, b = map(int, re.findall(r'\d+', find('访问').get('bounds')))
    start = b+round((b-a)/12)
    bottom = int(re.findall(r'\d+', find('后退').get('bounds'))[1])
    width = 2*int(screen(False, painted=False)[0])
    height = bottom-start
    assert abs(width/height-w/h) < .01, (width, height, initial)
    x, y = round(width*.37), start+round(height*.43)
    radius = width//9

    def pinch(before, after, dx=0, dy=0):
        result = adb('shell', 'am', 'instrument', '-w', '-e', 'mode', 'pinch',
                     '-e', 'x', str(x), '-e', 'y', str(y), '-e', 'dx', str(dx), '-e', 'dy', str(dy),
                     '-e', 'from', str(before), '-e', 'to', str(after), keyboard+'/.TestSwipe')
        assert 'INSTRUMENTATION_CODE: -1' in result, result

    pinch(radius, 2*radius)
    enlarged = read('Spread')
    assert abs(enlarged[0]-2000) < 30 and enlarged[5:] == (0, 0), enlarged
    viewport.check_zoom((w, h), enlarged[1:3], 200)
    assert abs(enlarged[3]-w*.37/2) <= 3 and abs(enlarged[4]-h*.43/2) <= 3, enlarged
    # This document target is away from the focal point. Verify the actual
    # compositor output and the coordinate mapping of a subsequent click.
    point = round(width*.62), start+round(height*.63)
    screen(False, sample=point)
    adb('shell', 'input', 'tap', *map(str, point))
    clicked = read('Tapped zoomed target')
    assert clicked[:5] == enlarged[:5] and clicked[5:] == (1, 1), clicked
    field = 'android.widget.EditText'
    assert find(field).get('text') == url+'#zoomed'
    for label, expected in [('后退', url), ('前进', url+'#zoomed')]:
        button = find(label)
        assert button.get('enabled') == 'true', label
        tap(button)
        assert find(field).get('text') == expected
        assert read('Same document '+label) == clicked and server.pinch_visits == 1
    tap(find('菜单'))
    find('缩放 · 100%')
    adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
    tap(find('标签页'))
    tap(find('新建标签页'))
    find('·  Mini Browser')
    visit(url)
    assert read('Unscaled second tab') == initial
    tap(find('标签页'))
    tap(find('1  ·  Lens-'))
    assert read('Restored first tab') == clicked
    distance = height//6
    adb('shell', 'input', 'swipe', str(x), str(y+distance), str(x), str(y), '1100')
    panned = read('One finger pan')
    assert panned[:4] == clicked[:4] and panned[5:] == clicked[5:]
    assert .8*h/12 <= panned[4]-clicked[4] <= 1.25*h/12, panned
    pinch(radius, radius, -round(width/8), -round(height/10))
    shifted = read('Two finger pan')
    assert shifted[:3] == panned[:3] and shifted[5:] == panned[5:], shifted
    assert abs(shifted[3]-panned[3]-w/16) < 4 and abs(shifted[4]-panned[4]-h/20) < 4, shifted
    pinch(2*radius, radius)
    restored = read('Pinch closed')
    assert abs(restored[0]-1000) <= 5 and max(restored[3:5]) <= 2, restored
    viewport.check_zoom((w, h), restored[1:3], 100)
    assert restored[5:] == (1, 1) and server.pinch_visits == 2
    tap(find('菜单'))
    tap(find('缩放 · 100%'))
    tap(find('125'))
    layout = read('Menu zoom')
    viewport.check_zoom((w, h), layout[1:3], 125)
    assert layout[0] == 1000 and layout[3:] == (0, 0, 1, 1), layout
    # Apply both scale and translation in each update. The document point
    # underneath the initial midpoint must follow the moving midpoint.
    dx, dy = round(width*.07), round(height*.05)
    pinch(radius, 2*radius, dx, dy)
    moved = read('Moving center at 125%')
    viewport.check_zoom(layout[1:3], moved[1:3], 200)
    assert abs(moved[3]-layout[1]*(x-dx)/(2*width)) < 4, moved
    assert abs(moved[4]-layout[2]*(y-start-dy)/(2*height)) < 4, moved
    assert abs(moved[0]-2000) < 30 and moved[5:] == (1, 1), moved
    visit(url+'?next')
    fresh = read('New document', next_document=True)
    assert fresh == (*layout[:3], 0, 0, 0, 0, 1000) and server.pinch_visits == 3, fresh
    print('Pinch focus, rendered target, hit test, tab isolation, panning and reset verified', flush=True)


def scroll_page(server):
    assert 'Success' in adb('install', '--no-streaming', os.path.join(os.environ['RUNNER_TEMP'], 'keyboard.apk'))
    server.scroll_visits = 0
    server.motion = {}
    url = 'http://127.0.0.1:8765/scroll'
    visit(url)

    def read(label):
        text = find('·  Still-', 35).get('text').split('Still-', 1)[1]
        state = tuple(map(int, text.split('-')))
        print(label, 'viewport width/height, page Y, pane X/Y, clicks, events:', state, flush=True)
        return state

    def read_fling(label, before):
        # A slow frame may outlast the title's idle timer. Compare successive
        # snapshots, then use the event counts at the two gesture boundaries.
        state = read(label)
        for _ in range(4):
            latest = read(label + ' settled')
            if latest == state and state[6] > before[6]:
                break
            state = latest
        else:
            raise RuntimeError(('Fling did not settle', before, state))
        deadline = monotonic() + 10
        while state[6] not in server.motion and monotonic() < deadline:
            sleep(.1)
        if state[6] not in server.motion:
            raise RuntimeError(('Missing scroll samples', state, sorted(server.motion)))
        samples = server.motion[state[6]][before[6]:]
        elapsed = samples[-1] - samples[0]
        print(label, 'event times in ms', samples, 'elapsed', elapsed, flush=True)
        assert elapsed > 200, (state, samples)
        return state

    initial = read('Initial')
    width, height = initial[:2]
    assert initial[2:7] == (0, 0, 0, 0, 0)
    cx, cy = map(int, screen(False, painted=False))
    # The offscreen bitmap is smaller than the display on high-density
    # phones. Convert actual input pixels to CSS pixels using the viewport.
    scale = width/(2*cx)
    distance = round(height*.25/scale)
    right, left = round(cx*1.52), round(cx*.46)
    y0, y1 = cy+distance//2, cy-distance//2
    def swipe(x, start, end, ms):
        return f'input swipe {x} {start} {x} {end} {ms}'

    def timed_swipe(mode):
        result = adb('shell', 'am', 'instrument', '-w', '-e', 'mode', mode, '-e', 'x', str(right),
                     '-e', 'from', str(y0), '-e', 'to', str(y1), keyboard+'/.TestSwipe')
        assert 'INSTRUMENTATION_CODE: -1' in result, result

    adb('shell', swipe(right, y0, y1, 1100))
    slow = read('Slow drag')
    drag = (y0-y1)*scale
    print('Expected drag in CSS pixels', drag, flush=True)
    assert .78*drag <= slow[2] <= 1.28*drag and slow[3:6] == (0,0,0), slow
    screen(False)  # The band below the center has actually moved into view.

    adb('shell', swipe(left, y0, y1, 1100))
    nested = read('Nested drag')
    assert nested[2] == slow[2] and .78*drag <= nested[4] <= 1.28*drag, nested
    x0, x1 = round(cx*.74), round(cx*.18)
    adb('shell', f'input swipe {x0} {cy} {x1} {cy} 1000')
    across = read('Horizontal pane')
    assert .78*(x0-x1)*scale <= across[3] <= 1.28*(x0-x1)*scale, across
    assert across[2] == slow[2] and across[4:6] == nested[4:6]

    # Same samples and release velocity for both flings. The shell swipe
    # command uses wall-clock time between synchronous dispatches and can
    # take longer than requested when the emulator is under load.
    timed_swipe('coast')
    coast = read_fling('Uninterrupted fling', across)
    assert coast[2]-slow[2] > 1.35*drag, coast
    assert coast[3:6] == across[3:6]
    timed_swipe('stop')
    stopped = read('Fling stopped by touch')
    assert 0 < stopped[2]-coast[2] < coast[2]-slow[2], stopped
    assert stopped[3:6] == coast[3:6], 'Stopping a fling must not click the document'
    adb('shell', f'input tap {right} {cy}')
    clicked = read('Next ordinary tap')
    assert clicked[2:5] == stopped[2:5] and clicked[5] == 1

    tabs = find('标签页')
    tap(tabs)
    tap(find('新建标签页'))
    find('·  Mini Browser')
    visit(url+'?second')
    assert read('Second tab')[:7] == initial[:7]
    tx, ty = center(tabs)
    adb('shell', swipe(right, y0, y1, 95)+f'; input tap {tx} {ty}')
    tap(find('1  ·  Still-'))
    assert read('Original tab')[:7] == clicked[:7]

    # A reversed drag must reduce the offset. At a different zoom, compare
    # in visual-viewport coordinates so the physical movement stays the same.
    adb('shell', swipe(right, y1, y0, 1100))
    reverse = read('Reverse drag')
    assert .78*drag <= clicked[2]-reverse[2] <= 1.28*drag and reverse[3:6] == clicked[3:6]
    tap(find('菜单'))
    tap(find('缩放 · 100%'))
    tap(find('125'))
    zoomed = read('Zoomed viewport')
    viewport.check_zoom(initial[:2], zoomed[:2], 125)
    assert zoomed[5] == 1, zoomed
    adb('shell', swipe(right, y0, y1, 1100))
    shifted = read('Zoomed drag')
    target = (y0-y1)*zoomed[0]/(2*cx)
    assert .78*target <= shifted[2]-zoomed[2] <= 1.28*target, (shifted, target)
    assert shifted[3:6] == zoomed[3:6]
    # API 34 InputShellCommand sends only DOWN and UP for duration 0.
    # A missing MOVE must neither lose the displacement nor synthesize a click.
    adb('shell', swipe(right, y0, y1, 0))
    sparse = read('Down and up without intermediate moves')
    assert sparse[2]-shifted[2] >= .9*target and sparse[3:6] == shifted[3:6], sparse
    timed_swipe('sparse')
    flick = read_fling('95 ms swipe without intermediate moves', sparse)
    assert flick[2]-sparse[2] > 1.35*target, flick
    assert flick[3:6] == sparse[3:6], flick
    for old, new in ((125, 75), (75, 100)):
        tap(find('菜单'))
        tap(find(f'缩放 · {old}%'))
        tap(find(str(new)))
        restored = read(f'Scale {new}%')
        viewport.check_zoom(initial[:2], restored[:2], new)
        assert restored[5] == 1, restored
    assert server.scroll_visits == 2
    print('Two-axis scrolling, fling, interruption, tab switch, reverse and zoom verified', flush=True)


def cold_starts(server):
    # Ordinary APK. Set the home page through the menu, then launch the
    # entire app afresh each time while retaining the same profile on disk.
    server.recoveries = server.rotations = 0
    server.frames = []
    def verify_home(number):
        try:
            find(f'·  Visit-{number}', 150, stop='页面已退出')
            screen(False)
            expected = [f'/frame/Visit-{i}/visible' for i in range(1, number+1)]
            end = monotonic()+8
            while len(server.frames) < number and monotonic() < end:
                sleep(.1)
            assert server.frames == expected, (server.frames, expected)
        finally:
            print('Home launch evidence', number, 'requests', server.recoveries,
                  'animation frames', server.frames, flush=True)
    url = 'http://127.0.0.1:8765/recover'
    visit(url)
    verify_home(1)
    tap(find('菜单'))
    x, y = center(find('缩放 · 100%'))
    top = center(find('添加当前页到书签'))[1]
    adb('shell', 'input', 'swipe', str(x), str(y), str(x), str(top), '320')
    tap(find('将当前页设为主页'))
    visit('http://127.0.0.1:8765/rotate')
    find('·  Session-0')
    tap(find('主页'))
    verify_home(2)
    previous = processes()
    setup = adb('logcat', '-d', '--pid', previous['host'], 'MiniBrowser:I', '*:S')
    print('Setup launch retries', setup.count('Restarting page slot 0 before ready'), flush=True)
    restarts = 0
    for trial in range(1, 9):
        adb('shell', 'am', 'force-stop', package)
        start()
        verify_home(trial+2)
        current = processes()
        assert set(current) == {'host', 'page0'} and all(current[k] != previous[k] for k in current)
        assert find('android.widget.EditText').get('text') == url
        assert find('标签页').get('text') == '1'
        assert server.recoveries == trial+2 and server.rotations == 1
        log = adb('logcat', '-d', '--pid', current['host'], 'MiniBrowser:I', '*:S')
        restarted = log.count('Restarting page slot 0 before ready')
        assert restarted <= 1 and log.count('Binding page slot 0') == 1+restarted
        assert log.count('Engine ready in slot 0') == 1
        restarts += restarted
        print('Fresh home launch', trial, current, 'automatic retries', restarted,
              'total requests', server.recoveries, flush=True)
        previous = current
    print('Eight cold starts reached the saved home page exactly once each, retries', restarts, flush=True)


def retry_cold_start():
    # The first service exits before receiving any navigation. No tap or
    # process restart from the test is allowed to recover the start page.
    host = adb('shell', 'pidof', package)
    find('0.1.0-dev  ·  Mini Browser', 120, stop='页面已退出')
    log = adb('logcat', '-d', 'MiniBrowser:I', '*:S')
    victim, = re.findall(r'Test exit PageService before ready pid (\d+)', log)
    assert log.count('Restarting page slot 0 before ready') == 1
    assert '页面进程尚未进入原生入口，最后阶段为宿主创建记录' in log
    assert log.count('Engine ready in slot 0') == 1 and log.count('Binding page slot 0') == 2
    current = processes()
    assert set(current) == {'host', 'page0'} and current['host'] == host and current['page0'] != victim
    assert find('标签页').get('text') == '1'
    print('Cold start retry kept host', host, 'and replaced first page', victim, current['page0'], flush=True)


def repeated_start_failure(server, initial):
    tap(find('标签页'))
    tap(find('新建标签页'))
    find('连续两次启动失败', 90)
    find('页面进程尚未进入原生入口')
    find('最后阶段为宿主创建记录')
    find('重新访问', button=True)
    assert processes() == initial and server.recoveries == 1
    log = adb('logcat', '-d', 'MiniBrowser:I', '*:S')
    assert log.count('Test exit Third before ready pid') == 2
    assert log.count('Binding page slot 2') == 2 and log.count('Restarting page slot 2 before ready') == 1
    assert 'Engine ready in slot 2' not in log
    # A user navigation starts a fresh attempt. Lose that process as well,
    # then verify that only its replacement receives the pending URL.
    visit('http://127.0.0.1:8765/recover')
    find('·  Visit-2', 120, stop='连续两次启动失败')
    log = adb('logcat', '-d', 'MiniBrowser:I', '*:S')
    victims = re.findall(r'Test exit Third before ready pid (\d+)', log)
    assert len(set(victims)) == 3 and log.count('Restarting page slot 2 before ready') == 2
    assert log.count('Binding page slot 2') == 4 and log.count('Engine ready in slot 2') == 1
    current = processes()
    assert current == dict(initial, page2=current['page2']) and current['page2'] not in victims
    tap(find('标签页'))
    tap(find('1  ·  Session-1'))
    find('·  Session-1')
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Session-2')
    assert server.rotations == 1 and server.recoveries == 2 and processes() == current
    print('Two startup exits stopped at the retry limit. New target requested once, existing tabs retained',
          victims, current, flush=True)


def slow_start(server):
    # Only the test copy delays the second engine thread, leaving both
    # service and Activity main loops free to process messages and timeouts.
    server.rotations = server.recoveries = 0
    visit('http://127.0.0.1:8765/rotate')
    find('·  Session-0')
    initial = processes()
    assert set(initial) == {'host', 'page0'}, initial
    tap(find('标签页'))
    tap(find('新建标签页'))
    deadline = monotonic()+35
    while monotonic()<deadline:
        events = adb('logcat', '-d', '--pid', initial['host'], 'MiniBrowser:I', '*:S')
        if 'Connected page slot 1 after' in events:
            assert 'Engine ready in slot 1' not in events
            break
        sleep(.15)
    else:
        raise RuntimeError('Second page did not bind')
    after_limit = monotonic()+46
    current = processes()
    assert current == dict(initial, page1=current['page1'])
    find('正在启动浏览内核', 12)
    sleep(max(0, after_limit-monotonic()))
    find('正在启动浏览内核', 7)
    assert processes() == current
    find('·  Mini Browser', 65)
    events = adb('logcat', '-d', '--pid', initial['host'], 'MiniBrowser:I', '*:S')
    elapsed = re.findall(r'Engine ready in slot 1 after (\d+) ms', events)
    assert len(elapsed) == 1 and int(elapsed[0]) >= 55000, elapsed
    visit('http://127.0.0.1:8765/recover')
    find('·  Visit-1')
    tap(find('标签页'))
    tap(find('1  ·  Session-0'))
    find('·  Session-0')
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Session-1')
    assert processes() == current and server.recoveries == server.rotations == 1
    print('Slow engine startup verified in', elapsed[0], 'ms, both tabs active', current, flush=True)
    repeated_start_failure(server, current)


def recovery(server):
    server.rotations = server.recoveries = 0
    visit('http://127.0.0.1:8765/rotate')
    find('Session-0')
    adb('shell', 'input', 'tap', *screen(False))
    find('Session-1')
    initial = processes()
    assert set(initial) == {'host', 'page0'}, initial
    tap(find('标签页'))
    tap(find('新建标签页'))
    find('·  Mini Browser')
    url = 'http://127.0.0.1:8765/recover'
    visit(url)
    find('Visit-1')
    current = processes()
    assert current == dict(initial, page1=current['page1'])
    victim = current['page1']
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
    assert adb('shell', 'pidof', package+':page1') == victim
    adb('shell', 'kill', '-9', victim)
    find('页面已退出', 25)
    find(f'页面 PID {victim}')
    find('最后阶段为运行消息循环')
    log = adb('logcat', '-d', '--pid', initial['host'], 'MiniBrowser:I', '*:S')
    assert 'Restarting page slot 1 before ready' not in log.split('Engine ready in slot 1')[-1]
    assert find('android.widget.EditText').get('text') == url
    tap(find('标签页'))
    tap(find('1  ·  Session-1'))
    find('·  Session-1')
    adb('shell', 'input', 'tap', *screen(False))
    find('Session-2')
    assert server.rotations == 1 and server.recoveries == 1
    tap(find('标签页'))
    tap(find('2  ·  页面已退出'))
    tap(find('重新访问', button=True))
    find('Visit-2')
    recovered = processes()
    assert recovered['page1'] != victim and server.recoveries == 2
    assert recovered == dict(initial, page1=recovered['page1'])
    # Also lose a ready service while a script is still being downloaded.
    # The local server records both document and subresource requests so a
    # hidden navigation or a duplicate retry cannot count as recovery.
    server.load_requests = []
    server.script_started, server.close_script = Event(), Event()
    pending_url = 'http://127.0.0.1:8765/loading-recovery'
    try:
        visit(pending_url)
        assert server.script_started.wait(40), server.load_requests
        assert processes() == recovered and adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
        assert adb('shell', 'pidof', package+':page1') == recovered['page1']
        adb('shell', 'kill', '-9', recovered['page1'])
        find('页面已退出', 25)
    finally:
        server.close_script.set()
    assert find('android.widget.EditText').get('text') == pending_url
    assert server.load_requests == ['document', 'script'] and processes() == initial
    tap(find('重新访问', button=True))
    find('·  Script-loaded', 100, stop='页面已退出')
    replacement = processes()
    assert replacement == dict(initial, page1=replacement['page1'])
    assert replacement['page1'] not in (victim, recovered['page1'])
    assert server.load_requests == ['document', 'script']*2, server.load_requests
    assert find('android.widget.EditText').get('text') == pending_url
    print('Android in-flight script recovery after explicit revisit', server.load_requests, flush=True)
    tap(find('标签页'))
    tap(find('关闭当前页'))
    find('·  Session-2')
    sleep(3)
    assert processes() == initial
    print('Android page exit, retained script and restart verified', current, recovered, flush=True)
    # System Back may navigate history or put a root task in the background.
    tap(find('菜单'))
    tap(find('退出浏览器', button=True))
    tap(find('取消', button=True))
    find('·  Session-2')
    assert processes() == initial
    tap(find('菜单'))
    tap(find('退出浏览器', button=True))
    tap(find('退出', button=True))
    deadline = monotonic()+12
    while monotonic()<deadline:
        foreground = adb('shell', 'dumpsys', 'activity', 'activities')
        resumed = [line for line in foreground.splitlines() if 'ResumedActivity' in line or 'topResumedActivity' in line]
        if (not any(name.startswith('page') for name in processes()) and
                resumed and all(package not in line for line in resumed)):
            print('Cancel retained the page, explicit exit released all Android page processes', flush=True)
            start()
            find('0.1.0-dev  ·  Mini Browser', 100)
            assert server.rotations == 1 and server.recoveries == 2
            assert server.load_requests == ['document', 'script']*2
            assert find('标签页').get('text') == '1'
            visit('http://127.0.0.1:8765/rotate')
            find('Session-0')
            assert server.rotations == 2
            adb('shell', 'input', 'tap', *screen(False))
            find('Session-1')
            print('One new tab, script, pixels and input after explicit exit verified', flush=True)
            return
        sleep(.5)
    raise RuntimeError(('Page left after finish', processes()))


def ime_ranges(start, end, first=-1, last=-1):
    # The keyboard observes only InputMethodService callbacks. The page title
    # below is an independent reading of the actual DOM selection.
    label = f'选区-{start}-{end}-{first}-{last}-end'
    find(label, 20, ime=True)
    print('Android IME reported', label, flush=True)


def selection_edits():
    def check(label, expected):
        find('Sel-'+expected+'-end', 20)
        print('Android web selection', label, expected, flush=True)

    def key(label, expected):
        tap(find('测试键'+label, 20, ime=True))
        check(label, expected)

    def chord(modifier, code, expected):
        adb('shell', 'input', 'keycombination', 'KEYCODE_'+modifier+'_LEFT', 'KEYCODE_'+code)
        check(modifier+'+'+code, expected)

    # R abbreviates one astral character in the title. Offsets are UTF-16.
    key('原文', 'aR中b-5-5-0-0')
    ime_ranges(5, 5)
    chord('CTRL', 'A', 'aR中b-0-5-1-0')
    ime_ranges(0, 5)
    adb('shell', 'input', 'text', 'x')
    check('replace', 'x-1-1-1-0')
    chord('CTRL', 'A', 'x-1-1-2-0')  # Cancelled by the page.
    adb('shell', 'input', 'text', 'b')
    check('append', 'xb-2-2-2-0')
    key('全选', 'xb-0-2-2-0')
    key('原文', 'aR中b-5-5-2-0')
    adb('shell', 'input', 'keyevent', 'KEYCODE_MOVE_HOME')
    check('Home', 'aR中b-0-0-2-0')
    chord('SHIFT', 'MOVE_END', 'aR中b-0-5-2-0')
    adb('shell', 'input', 'keyevent', 'KEYCODE_MOVE_END')
    check('End', 'aR中b-5-5-2-0')
    chord('SHIFT', 'DPAD_LEFT', 'aR中b-4-5-2-1')
    key('定位', 'aR中b-1-1-2-1')
    key('右选', 'aR中b-1-3-2-2')
    ime_ranges(1, 3)
    key('替换', 'aX中b-2-2-2-2')
    key('全选', 'aX中b-0-4-2-2')
    key('原文', 'aR中b-5-5-2-2')
    ime_ranges(5, 5)
    key('反选', 'aR中b-1-4-2-2')
    ime_ranges(1, 4)
    key('定位', 'aR中b-1-1-2-2')
    ime_ranges(1, 1)
    key('批选', 'aR中b-1-4-2-2')
    ime_ranges(1, 1)
    tap(find('测试键结束', 20, ime=True))
    ime_ranges(1, 4)
    key('替换', 'aXb-2-2-2-2')
    key('全选', 'aXb-0-3-2-2')
    # Exercise back-to-back hardware characters in a single input command.
    # Check each distinct replacement in both the DOM and the system IME.
    for text in ('river', 'orchard', 'meadow', 'river'):
        adb('shell', 'input', 'text', text)
        check('burst', f'{text}-{len(text)}-{len(text)}-2-2')
        ime_ranges(len(text), len(text))
        key('全选', f'{text}-0-{len(text)}-2-2')
    key('确认', '测试43-4-4-2-2')
    key('退格', '测试4-3-3-2-2')
    key('追加', '测试42-4-4-2-2')
    # Both fields request the same keyboard type. A new connection must start
    # with the second field's own range, then restore the first field's caret.
    adb('shell', 'input', 'keyevent', 'KEYCODE_MOVE_HOME')
    find('Second-1-3-end', 20)
    find('初始-1-3-end', 20, ime=True)
    tap(find('测试键替换', 20, ime=True))
    find('Second-aXb-end', 20)
    ime_ranges(2, 2)
    adb('shell', 'input', 'keyevent', 'KEYCODE_MOVE_END')
    check('restored first field', '测试42-4-4-2-2')
    find('初始-4-4-end', 20, ime=True)
    print('Android IME selection restored across same-type fields', flush=True)


def chinese_input(server, suite):
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
    visit('http://127.0.0.1:8765/'+('form' if suite == 'ime' else suite))
    find('Form-ready')
    previous = adb('shell', 'settings', 'get', 'secure', 'default_input_method')
    service = keyboard+'/.TestKeyboard'
    assert 'Success' in adb('install', '--no-streaming', os.path.join(os.environ['RUNNER_TEMP'], 'keyboard.apk'))
    try:
        # Package installation can finish before the input method service
        # processes the package-added notification on a cold emulator.
        deadline = monotonic() + 30
        while service not in adb('shell', 'ime', 'list', '-a', '-s').splitlines():
            if monotonic() >= deadline:
                raise RuntimeError('Test keyboard did not register with the Android input manager')
            sleep(.4)
        adb('shell', 'ime', 'enable', service)
        adb('shell', 'ime', 'set', service)
        assert adb('shell', 'settings', 'get', 'secure', 'default_input_method') == service
        left, footer = center(find('后退'))
        right, top = center(find('访问'))
        adb('shell', 'input', 'tap', str((left+right)//2), str((top+footer)//2))
        find('Field-focused', 20)
        find('初始-0-0-end', 20, ime=True)
        if suite == 'keyorder':
            tap(find('测试键原文', 20, ime=True))
            find('Order-1-end', 20, stop='Order-error-')
            ime_ranges(5, 5)
            tap(find('测试键连打', 20, ime=True))
            find('Order-124-end', 30, stop='Order-error-')
            ime_ranges(4, 4)
            print('Android 124 ordered DOM key and input events verified', flush=True)
        elif suite == 'shortcuts':
            import android_clipboard
            android_clipboard.check_shortcuts(find, tap, ime_ranges, adb)
        elif suite == 'clipboard':
            import android_clipboard
            android_clipboard.check(find, tap, ime_ranges)
        elif suite == 'selection':
            selection_edits()
        else:
            for action, value in [('拼音', 'ceshi'), ('候选', '测试'), ('确认', '测试43'),
                                  ('退格', '测试4'), ('追加', '测试42'),
                                  ('插入', '测试42+1f680+20bb7'), ('双删', '测试42')]:
                tap(find('测试键'+action, 20, ime=True))
                find('Typed-'+value+'-end', 20)
                if action in ('拼音', '候选'):
                    ime_ranges(len(value), len(value), 0, len(value))
                elif action == '插入':
                    ime_ranges(6, 6)
                else:
                    ime_ranges(len(value), len(value))
                print('Android IME edit verified', action, value, flush=True)
        tap(find('测试键提交', 20, ime=True))
        find('已提交-42', 25)
        assert server.submitted == '测试42'
        print('Android IME', suite, 'edits and UTF-8 form submission verified', flush=True)
        if suite in ('clipboard', 'shortcuts'):
            android_clipboard.check_password(visit, find, tap, center, adb, shortcuts=suite=='shortcuts')
    finally:
        if '/' in previous:
            adb('shell', 'ime', 'set', previous, check=False)
        adb('shell', 'ime', 'disable', service, check=False)
        adb('uninstall', keyboard, check=False)


def visibility_check():
    import visibility
    with visibility.site() as server:
        adb('reverse', 'tcp:8767', f'tcp:{server.server_port}')
        visit('http://127.0.0.1:8767/page')
        find('·  Foreground-0')
        screen(False)
        first = processes()
        tap(find('标签页'))
        tap(find('新建标签页'))
        find('·  Mini Browser', 120)
        both = processes()
        assert both == dict(first, page1=both['page1'])

        def restore():
            tap(find('标签页'))
            tap(find('1  ·  Foreground-0'))

        visibility.transition(server, restore)
        find('·  Foreground-1')
        screen(False)
        adb('shell', 'input', 'keyevent', 'KEYCODE_HOME')
        visibility.transition(server, start)
        find('·  Foreground-2')
        screen(False)
        assert processes() == both
        print('Android retained document, painting and animation resume verified', flush=True)


def reopen():
    tap(find('菜单'))
    tap(find('退出浏览器', button=True))
    tap(find('退出', button=True))
    start_after_exit()


def start_after_exit():
    deadline = monotonic()+20
    while any(p.startswith('page') for p in processes()):
        if monotonic() >= deadline:
            raise RuntimeError('Previous page still running')
        sleep(.4)
    start()
    find('0.1.0-dev  ·  Mini Browser', 100)
    assert find('标签页').get('text') == '1'


def new_tab():
    first = processes()
    assert set(first) == {'host', 'page0'}
    tap(find('标签页'))
    tap(find('新建标签页'))
    find('·  Mini Browser', 120)
    now = processes()
    assert now == dict(first, page1=now['page1'])
    return now


def file_picker_check():
    from file_picker import binary, exercise, fixtures
    from upload_reads import scenario
    first = processes()

    def publish_fixture(local):
        target = '/sdcard/Download/'+local.name
        adb('push', str(local), target)
        adb('shell', 'am', 'broadcast', '-a', 'android.intent.action.MEDIA_SCANNER_SCAN_FILE',
            '-d', 'file://'+target)

    with TemporaryDirectory() as temp:
        for name, data in fixtures.items():
            local = Path(temp)/name
            local.write_bytes(data)
            publish_fixture(local)

    def check(title, url):
        find('·  '+title, 45, stop='Read-error' if title.startswith('Read-') else 'Pick-error')
        assert find('android.widget.EditText').get('text') == url
        assert processes() == first
        document_grants(title)
        print('Android picker', title, flush=True)

    def select(site, names, detached, navigate=None, *, rotate=False):
        adb('shell', 'input', 'tap', *screen(False))
        find('选择文件上传', 18)
        message = find(site, 8).get('text')
        assert message.startswith(site+'\n') and ('最多选择' in message) == (len(names) == 2 or bool(detached))
        if detached:
            assert detached.wait(12), 'Input was not replaced during selection'
        tap(find('选择文件', button=True))
        label = Path(names[0] if names else binary).stem
        try:
            document = find(label, 8, picker=True)
        except RuntimeError:
            tap(find('Show roots', 10, picker=True))
            tap(find('Downloads', 10, picker=True))
            document = find(label, 20, picker=True)
        if navigate:
            navigate()
        if rotate:
            adb('shell', 'wm', 'user-rotation', 'lock', '1')
            screen(True, painted=False)
            document = find(label, 25, picker=True)
            assert processes() == first
        if not names:
            adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
        elif len(names) == 1:
            tap(document)
        else:
            x, y = map(str, center(document))
            adb('shell', 'input', 'swipe', x, y, x, y, '900')
            tap(find(Path(names[1]).stem, 12, picker=True))
            tap(find('Open', 12, picker=True))

    exercise(visit, select, check, reverse=adb)
    with TemporaryDirectory() as temp, scenario(Path(temp), reverse=adb) as (site, seen):
        for name in ('slow.bin', 'retry.bin'):
            publish_fixture(Path(temp)/name)
        visit(site+'/start')
        check('Read-ready', site+'/start')
        select(site, ['slow.bin'], None, rotate=True)
        check('Read-sent-slow.bin', site+'/start')
        assert seen == ['/slow.bin'], seen
        screen(True)
        adb('shell', 'wm', 'user-rotation', 'lock', '0')
        screen(False)
        visit(site+'/fresh')
        check('Read-ready', site+'/fresh')
        select(site, ['retry.bin'], None)
        check('Read-sent-retry.bin', site+'/fresh')
        assert seen == ['/slow.bin', '/retry.bin'], seen
        print('Android selected 16 MiB across picker rotation and uploaded again in portrait', flush=True)


def form_history_check():
    if os.environ['MMB_UI_SUITE'] == 'uploads':
        from uploads import exercise
    elif os.environ['MMB_UI_SUITE'] == 'frameforms':
        from frame_forms import exercise
    else:
        from form_history import exercise
    first = processes()

    def action(name):
        tap(find({'back': '后退', 'forward': '前进', 'refresh': '刷新'}[name], button=True))

    def choose(accept, before_answer=None):
        find('重新提交表单', 18)
        if before_answer:
            before_answer()
        tap(find('重新提交' if accept else '取消', button=True))

    def check(title, url):
        find('·  '+title, 35, stop='Order-error')
        assert find('android.widget.EditText').get('text') == url
        assert processes() == first
        print('Android form', title, url, flush=True)

    exercise(visit, action, choose, check, reverse=adb)


def reader_history():
    from cookie_history import scenario
    with scenario(reverse=adb) as (steps, seen):
        first = processes()
        for action, url, title, final, count in steps:
            if action == 'visit':
                visit(url)
            elif action == 'recover':
                both = new_tab()
                tap(find('标签页'))
                tap(find('释放内存', button=True))
                find('休眠 1 个后台标签')
                tap(find('休眠', button=True))
                expected = dict(host=both['host'], page1=both['page1'])
                deadline = monotonic()+20
                while processes() != expected:
                    assert monotonic() < deadline, 'Reader process still running'
                    sleep(.4)
                tap(find('标签页'))
                tap(find('1  ·  已休眠 · Read-typed-refresh'))
                find('此标签已释放内存')
                assert find('android.widget.EditText').get('text') == final
                assert len(seen) == count-1 and processes() == expected
                tap(find('重新访问', button=True))
            else:
                tap(find({'back': '后退', 'forward': '前进', 'refresh': '刷新'}[action], button=True))
            find('·  '+title, 100 if action == 'recover' else 35, stop='Read-error-')
            address = find('android.widget.EditText').get('text')
            print('Android history', action, title, address, len(seen), flush=True)
            assert address == final and len(seen) == count
            current = processes()
            if action == 'recover':
                assert current == dict(expected, page0=current['page0']) and current['page0'] != first['page0']
            else:
                assert current == first


def reader_profile():
    import preference_profile
    with preference_profile.site() as reader:
        adb('reverse', 'tcp:8767', f'tcp:{reader.server_port}')
        for index, steps in enumerate(preference_profile.launches):
            if index:
                reopen()
            for step in steps:
                if step == 'new':
                    new_tab()
                elif step in ('cancel', 'confirm', 'scope-cancel', 'scope-confirm'):
                    tap(find('菜单'))
                    tap(find('网站数据', button=True))
                    # The API 34 dialog theme uppercases Latin button text.
                    tap(find('持久 COOKIE', button=True))
                    find('网站数据 · 持久 Cookie')
                    if step.startswith('scope-'):
                        find('localhost  ·  1 条（仅此主机）')
                        tap(find('127.0.0.1  ·  2 条（仅此主机）'))
                        find('清除所选范围的持久 Cookie')
                        find('127.0.0.1（仅此主机）')
                    else:
                        tap(find('全部清除…', button=True))
                        find('清除所有网站的持久 Cookie')
                    tap(find('取消' if step.endswith('cancel') else '清除数据', button=True))
                    if step.endswith('confirm'):
                        find('网站数据 · 持久 Cookie')
                        if step == 'scope-confirm':
                            find('localhost  ·  1 条（仅此主机）', stop='127.0.0.1  ·  2 条')
                        else:
                            find('暂无持久 Cookie')
                        tap(find('关闭', button=True))
                    find('·  Layout-')
                else:
                    url = f'http://{preference_profile.host(step)}:8767/layout/{step}'
                    visit(url)
                    find('·  Layout-'+step, 35, stop='Layout-error-')
                    assert find('android.widget.EditText').get('text') == url


def storage_burst_check():
    from storage_burst import COUNT, LIVE_LIMIT, OVERFLOW_COUNT, scenario
    def heading(role, state):
        expected = f'Burst-{role}-{state}-{count}'
        start = monotonic()
        if role == 'writer':
            # The larger run waits for eight queued writers to take over slots.
            # Bound idle time independently of time spent making progress.
            best, idle = -1, start + 65
            while monotonic() < min(idle, start + 210):
                title = find('·  Burst-writer-', 65, stop='Burst-writer-error').get('text')
                match = re.search(r'Burst-writer-(ready|done)-(\d+)$', title)
                assert match, title
                phase, received = match[1], int(match[2])
                assert 0 < received <= count, title
                progress = received + (count if phase == 'done' else 0)
                if progress > best:
                    best, idle = progress, monotonic() + 65
                    print('Android writer', count, phase, received, round(monotonic()-start, 1), flush=True)
                if title.endswith('·  '+expected):
                    break
                sleep(1)
            else:
                raise RuntimeError(('Storage writer did not finish', count, best, title))
        else:
            find('·  '+expected, 65, stop='Burst-'+role+'-error')
        print('Android embedded storage', expected, round(monotonic()-start, 1), flush=True)

    # Keep the first set of ports reserved so the second run cannot reuse an
    # origin that already contains a draft in this same browser profile.
    from contextlib import ExitStack
    with ExitStack() as stack:
        for count in (COUNT, OVERFLOW_COUNT, LIVE_LIMIT):
            home = stack.enter_context(scenario(reverse=adb, count=count, rotate=count == LIVE_LIMIT))
            visit(home+'/reader')
            heading('reader', 'ready')
            pair = new_tab()
            visit(home+'/writer')
            heading('writer', 'done')
            tap(find('标签页'))
            tap(find(f'1  ·  Burst-reader-done-{count}', stop='Burst-reader-error'))
            heading('reader', 'done')
            assert processes() == pair
            reopen()
            visit(home+'/reopen')
            heading('reopen', 'done')


def storage_embeds_check():
    from storage_embeds import scenario
    with scenario(reverse=adb) as (initial, reopened):
        current = processes()
        for number, (role, url) in enumerate(initial.items()):
            if number:
                tap(find('标签页'))
                tap(find('新建标签页'))
                find('·  Mini Browser', 100)
                now = processes()
                assert now == {**current, f'page{number}': now[f'page{number}']}
                current = now
            visit(url)
            expected = ('done' if role == 'writer' else 'ready')+'-'+role
            find('·  Embed-'+expected, 45, stop='Embed-error-')
            assert find('android.widget.EditText').get('text') == url
            print('Android embedded storage', expected, flush=True)
        tap(find('标签页'))
        for number, role in enumerate(initial, 1):
            state = 'done' if role in ('reader', 'writer') else 'ready'
            find(f'{number}  ·  Embed-{state}-{role}', 20, stop='Embed-error-')
        assert processes() == current
        tap(find('1  ·  Embed-done-reader'))
        find('·  Embed-done-reader')
        reopen()
        for role, url in reopened.items():
            visit(url)
            find('·  Embed-read-'+role, 35, stop='Embed-error-')
            print('Android embedded storage restart', role, flush=True)


def storage_partitions_check():
    from storage_partitions import scenario
    with scenario(reverse=adb) as (target, kept, rounds):
        for index, steps in enumerate(rounds):
            if index:
                reopen()
            current = processes()
            for url, expected in steps:
                visit(url)
                find('·  '+expected, 35, stop='Part-error-')
                assert find('android.widget.EditText').get('text') == url
                assert processes() == current
                print('Android partition', url, expected, flush=True)
            if index == 1:
                tap(find('菜单'))
                tap(find('网站数据', button=True))
                find('网站数据 · 本机存储')
                find(kept+'  ·  ')
                tap(find(target+'  ·  '))
                find('清除此网站的本地存储')
                find(target)
                tap(find('清除数据', button=True))
                find(kept+'  ·  ')
                tap(find('关闭', button=True))
                find('·  Part-removed', 30, stop='Part-error-')
                assert processes() == current
                print('Android embedded clear event and retained session verified', flush=True)


def storage_contention_check():
    import storage_contention
    from storage_limits import warning
    with storage_contention.site() as store:
        adb('reverse', 'tcp:8767', f'tcp:{store.server_port}')
        origin = 'http://127.0.0.1:8767/'

        def heading(label):
            title = find(label, 45, stop='Race-error-').get('text')
            print('Android quota race', title, flush=True)
            return title

        def switch(index, expected):
            tap(find('标签页'))
            item = find(f'{index}  ·  ', 15, stop='Race-error-')
            assert item.get('text').endswith(expected), item.attrib
            tap(item)
            assert heading(expected).endswith('0.1.0-dev  ·  '+expected)
            assert processes() == current

        visit(origin+'left')
        heading('Armed-left')
        pair = new_tab()
        visit(origin+'right')
        heading('Claim-right')
        assert all(event.wait(15) for event in store.claims.values())
        tap(find('标签页'))
        tap(find('新建标签页'))
        find('·  Mini Browser', 100)
        current = processes()
        assert current == dict(pair, page2=current['page2'])
        visit(origin+'inspect')
        title = heading('Saved-')
        winner = title.split('Saved-')[-1]
        assert winner in store.claims and warning not in title
        for index, side in enumerate(('left', 'right'), 1):
            prefix = '' if side == winner else warning+'  ·  '
            switch(index, prefix+'Claim-'+side)
        print('Android quota race saved', winner, 'only the other tab warned', flush=True)
        store.winner = winner
        store.release.set()
        heading('0.1.0-dev  ·  Merged-right')
        switch(1, 'Merged-left')
        reopen()
        visit(origin+'restart')
        assert warning not in heading('Verified-restart')
        print('Android automatic quota retry, storage events and restart verified', flush=True)


def storage_guard_check(navigation):
    import storage_limits
    from contextlib import contextmanager

    @contextmanager
    def block_writes():
        lock = '/data/user/0/'+package+'/files/.mmb-data.lock'
        mode = adb('shell', 'stat', '-c', '%a', lock)
        assert re.fullmatch('[0-7]{3,4}', mode)
        try:
            adb('shell', 'chmod', '400', lock)
            yield
        finally:
            adb('shell', 'chmod', mode, lock)

    def heading(stage, warning=''):
        label = '0.1.0-dev  ·  '+(warning+'  ·  ' if warning else '')+'Limit-'+stage
        print('Android guard', find(label, 30, stop='Limit-error-').get('text'), flush=True)

    def load(stage, warning=''):
        visit('http://127.0.0.1:8767/'+stage)
        heading(stage, warning)

    def close_prompt(exit_all=False, count=1):
        tap(find('菜单' if exit_all else '标签页'))
        tap(find('退出浏览器' if exit_all else '关闭当前页', button=True))
        find(f'{count} 个标签页有未保存的网站数据', 15)

    def choose(label):
        tap(find(label, button=True))

    pending = storage_limits.warning
    with storage_limits.site() as store:
        adb('reverse', 'tcp:8767', f'tcp:{store.server_port}')
        if navigation:
            def navigation_prompt(action):
                print('Android navigation prompt', action, flush=True)
                if action == '访问':
                    visit('http://127.0.0.1:8767/read-route')
                elif action == '系统返回':
                    adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
                else:
                    tap(find(action, 12, button=True))
                find('1 个标签页有未保存的网站数据', 12)
                label = {'系统返回':'后退', '主页':'回主页'}.get(action, action)
                find('仍然'+label, 10, button=True)

            original = processes()
            storage_limits.guard_navigation(store, load, heading, block_writes, navigation_prompt,
                                            lambda _, label: choose(label), system_back=True)
            assert processes() == original
            reopen()
            load('read-route')
            assert processes()['page0'] != original['page0']
            assert store.visits == ['seed', 'route', 'read-route', 'read-route']
            print('Android navigation guard and cold readback verified', flush=True)
            return
        load('guard')
        assert store.waiting.wait(10)
        both = new_tab()
        with block_writes():
            load('draft', pending)
            close_prompt()
            choose('取消')
            heading('draft', pending)
            assert processes() == both
            close_prompt()
            choose('重试保存')
            heading('draft', pending+'，重试失败')
            tap(find('标签页'))
            tap(find('1  ·  Limit-guard'))
            heading('guard')
            close_prompt(True)
            choose('取消')
            heading('guard')
            close_prompt(True)
            store.resume.set()
            assert store.finish.wait(20), 'The page did not edit while the dialog was open'
            # UI automation waits for the dialog to be idle before tapping.
            choose('仍然退出')
            heading('late', pending)
            assert processes() == both
            print('Android stale exit ignored after a second tab failed to save', flush=True)
        close_prompt(True, 2)
        choose('重试保存')
        heading('late')
        tap(find('标签页'))
        tap(find('2  ·  Limit-draft'))
        heading('draft')
        assert processes() == both
        tap(find('标签页'))
        choose('关闭当前页')
        heading('late')
        reopen()
        load('guard-read')
        new_tab()
        with block_writes():
            load('discard', pending)
            close_prompt()
            choose('仍然关闭')
            heading('guard-read')
            assert find('标签页').get('text') == '1'
            load('quit', pending)
            close_prompt(True)
            choose('仍然退出')
            start_after_exit()
        load('guard-read')
        assert store.visits == ['guard', 'draft', 'guard-read', 'discard', 'quit', 'guard-read']
        print('Android cancel, retry, merged restart and explicit discard verified', flush=True)


def storage_limits_check():
    import storage_limits
    with storage_limits.paired((8767, 8766)) as (store, frame):
        adb('reverse', 'tcp:8767', f'tcp:{store.server_port}')
        adb('reverse', 'tcp:8766', f'tcp:{frame.server_port}')

        def load(stage):
            url = 'http://127.0.0.1:8767/'+stage
            visit(url)
            heading = find('Limit-'+stage, 45, stop='Limit-error-').get('text')
            print('Android storage limit', stage, heading, flush=True)
            assert find('android.widget.EditText').get('text') == url
            if stage not in ('blocked', 'idle'):
                assert storage_limits.warning not in heading

        load('fill')
        reopen()
        load('shrink')
        reopen()
        # Only the disposable emulator can change the isolated test profile.
        # Deny writes to the lock, leaving the previous document readable.
        lock = '/data/user/0/'+package+'/files/.mmb-data.lock'
        mode = adb('shell', 'stat', '-c', '%a', lock)
        assert re.fullmatch('[0-7]{3,4}', mode)
        try:
            adb('shell', 'chmod', '400', lock)
            load('blocked')
            assert store.waiting.wait(10)
            warned = storage_limits.warning in find('Limit-blocked').get('text')
        finally:
            adb('shell', 'chmod', mode, lock)
        # Before the page retries, the only background tab has unsaved
        # edits. Check the actual tab picker and its available actions.
        assert warned, 'No visible warning when the storage commit failed'
        both = new_tab()
        tap(find('标签页'))
        pending = find('1  ·  '+storage_limits.warning)
        picker = adb('exec-out', 'uiautomator', 'dump', '/dev/tty')
        assert '关闭当前页' in picker and '释放内存' not in picker, picker
        tap(pending)
        find('Limit-blocked')
        store.resume.set()
        assert storage_limits.warning in find('Limit-partial', 25, stop='Limit-error-').get('text')
        print('Android warning retained while only the frame was unsaved', flush=True)
        store.finish.set()
        find('0.1.0-dev  ·  Limit-retried', 25, stop='Limit-error-')
        tap(find('标签页'))
        tap(find('2  ·  Mini Browser'))
        find('·  Mini Browser')
        tap(find('标签页'))
        find('释放内存', button=True)
        tap(find('1  ·  Limit-retried'))
        assert processes() == both
        print('Android failed commit, sleep guard, warning and same-page retry verified', flush=True)
        reopen()
        load('verified')
        original = processes()

        def retry():
            tap(find('菜单'))
            tap(find('重试保存', 15, button=True))

        mode = adb('shell', 'stat', '-c', '%a', lock)
        assert re.fullmatch('[0-7]{3,4}', mode)
        try:
            adb('shell', 'chmod', '400', lock)
            load('idle')
            find(storage_limits.warning+'  ·  Limit-idle', 20)
            retry()
            find(storage_limits.warning+'，重试失败  ·  Limit-idle', 20)
        finally:
            adb('shell', 'chmod', mode, lock)
        retry()
        find('0.1.0-dev  ·  Limit-idle', 20, stop='Limit-error-')
        assert processes() == original
        tap(find('菜单'))
        find('网站数据', button=True)
        menu = adb('exec-out', 'uiautomator', 'dump', '/dev/tty')
        assert '重试保存' not in menu and '退出浏览器' in menu, menu
        adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
        find('0.1.0-dev  ·  Limit-idle')
        reopen()
        load('idle-read')
        assert store.visits == ['fill', 'shrink', 'blocked', 'verified', 'idle', 'idle-read']
        print('Android manual retry failed then saved both idle frames without a page edit', flush=True)


def storage():
    import site_data
    with site_data.site() as store:
        adb('reverse', 'tcp:8767', f'tcp:{store.server_port}')
        def load(stage, port=8767):
            url = f'http://127.0.0.1:{port}/'+('write' if stage == 'reload' else stage)
            if stage == 'reload':
                tap(find('刷新'))
            else:
                visit(url)
            find('·  Storage-'+stage, 35, stop='Storage-error-')
            assert find('android.widget.EditText').get('text') == url
            print('Android Web Storage', stage, flush=True)

        def switch_and_check(number, expected):
            tap(find('标签页'))
            tap(find(f'{number}  ·  Storage-'))
            find('·  Storage-'+expected, 30, stop='Storage-error-')
            assert processes() == current
            print('Android live storage', expected, flush=True)
        load('write')
        load('reload')
        current = new_tab()
        load('second')
        switch_and_check(1, 'changed')
        load('merge')
        switch_and_check(2, 'synced')
        load('remove')
        switch_and_check(1, 'removed')
        reopen()
        load('resume')
        current = new_tab()
        with site_data.site() as foreign:
            adb('reverse', 'tcp:8766', f'tcp:{foreign.server_port}')
            load('empty', 8766)
            assert foreign.visits == ['empty']
        load('clear')
        switch_and_check(1, 'erased')
        reopen()
        load('empty')
        assert store.visits == ['write', 'reload', 'second', 'merge', 'remove', 'resume', 'clear', 'empty']

        def manager():
            tap(find('菜单'))
            tap(find('网站数据', button=True))
            find('网站数据 · 本机存储')

        manager()
        find('暂无网站本地存储数据')
        tap(find('关闭', button=True))
        with site_data.site() as foreign:
            adb('reverse', 'tcp:8766', f'tcp:{foreign.server_port}')
            load('write', 8766)
            load('manage')
            current = new_tab()
            load('observe')
            for action in ('取消', '清除数据'):
                manager()
                find('http://127.0.0.1:8766  ·  ')
                item = find('http://127.0.0.1:8767  ·  ')
                assert re.search(r'[1-9]\d* 字节$', item.get('text'))
                tap(item)
                find('清除此网站的本地存储')
                find('http://127.0.0.1:8767')
                tap(find(action, button=True))
                if action == '取消':
                    find('·  Storage-observe', stop='Storage-error-')
            find('http://127.0.0.1:8766  ·  ')
            tap(find('关闭', button=True))
            find('·  Storage-clean-observe', stop='Storage-error-')
            switch_and_check(1, 'clean-manage')
            reopen()
            load('empty')
            load('read', 8766)
            assert foreign.visits == ['write', 'read']
            assert store.visits[-3:] == ['manage', 'observe', 'empty']
            print('Android site manager cancel, clear, two live tabs, restart and separate port verified', flush=True)


def history():
    with webapp.site() as port:
        adb('reverse', 'tcp:8767', f'tcp:{port}')
        origin = 'http://127.0.0.1:8767'
        visit(origin+'/app')
        find('·  '+webapp.title, 30)
        field = 'android.widget.EditText'
        assert find(field).get('text') == origin+'/basket/42'
        for label, title, path in [('后退', 'Items-back', '/app'), ('前进', 'Basket-forward', '/basket/42')]:
            button = find(label)
            assert button.get('enabled') == 'true', label
            tap(button)
            find('·  '+title, 25)
            assert find(field).get('text') == origin+path
            print('Android same-document history verified', title, path, flush=True)
    for fragment, expected in webapp.routes:
        with webapp.site() as port:
            adb('reverse', 'tcp:8767', f'tcp:{port}')
            visit(origin+'/app'+fragment)
            find('·  '+expected, 35)
            path = '/branch' if fragment == '#limit' else '/basket/42'
            assert find(field).get('text') == origin+path
            print('Android scripted history verified', expected, path, flush=True)


def fill_tabs(load):
    for n in (2, 3, 4):
        tap(find('标签页'))
        tap(find('新建标签页'))
        find('·  Mini Browser')
        load()
        assert find('标签页').get('text') == str(n)


def close_extra_tabs():
    for n in (3, 2, 1):
        tap(find('标签页'))
        tap(find('关闭当前页'))
        assert find('标签页').get('text') == str(n)


def install_test_copy(root):
    subprocess.run(['bash', 'ci/android-test-copy.sh', str(root)], check=True)
    assert 'Success' in adb('install', '-t', '--no-streaming', str(root / 'test.apk'))


def socket_exchange(tls=None):
    import realtime
    with realtime.site(tls, device_port=8767) as (port, url):
        adb('reverse', 'tcp:8767', f'tcp:{port}')
        visit(url)
        find('·  Mini-42', 30)
        assert find('android.widget.EditText').get('text') == url


def dav_round_trip(root, endpoint, remote, port):
    import hashlib
    install_development(adb)
    print('Android WebDAV installed unmodified development APK', flush=True)
    adb('reverse', 'tcp:8768', f'tcp:{port}')
    pem = (root/'root.pem').read_bytes()
    der = ssl.PEM_cert_to_DER_cert(pem.decode('ascii'))
    fingerprint = hashlib.sha256(der).hexdigest().upper()
    # Never copy either private key to the emulator.
    documents = {'issuer.pem': pem, 'issuer.der': der, 'leaf.pem': (root/'server.pem').read_bytes(),
                 'multiple.pem': pem+pem, 'large.pem': pem.ljust(65537, b' ')}
    staged = None

    def stage_document(name):
        # DocumentsUI only exposes the visible rows. Keep just the requested
        # fixture in Downloads, including when the picker reopens in Recent.
        nonlocal staged
        if staged == name:
            return
        if staged is not None:
            adb('shell', 'rm', '/sdcard/Download/'+staged)
        data = documents[name]
        local = root/name
        local.write_bytes(data)
        target = '/sdcard/Download/'+name
        adb('push', str(local), target)
        assert adb('shell', 'sha256sum', target).split()[0] == hashlib.sha256(data).hexdigest()
        adb('shell', 'am', 'broadcast', '-a', 'android.intent.action.MEDIA_SCANNER_SCAN_FILE',
            '-d', 'file://'+target)
        staged = name
        print('Staged WebDAV certificate', name, len(data), flush=True)

    start()
    find('·  Mini Browser', 100)
    log = root / 'requests.log'
    url = 'https://127.0.0.1:8768/settings.mmb'
    print('::add-mask::'+endpoint['MMB_DAV_PASSWORD'], flush=True)

    def zoom(old, new=None):
        tap(find('菜单'))
        level = find(f'缩放 · {old}%')
        if new:
            tap(level)
            tap(find(str(new)))

    def form(pull=False):
        tap(find('菜单'))
        tap(find('从 WebDAV 拉取' if pull else '推送到 WebDAV'))
        if pull:
            tap(find('继续', button=True))
        find('拉取 WebDAV 配置' if pull else '推送 WebDAV 配置')
        find('使用系统证书', 15)

    def select(name, action='accept'):
        stage_document(name)
        tap(find('选择 CA 证书', button=True))
        try:
            document = find(name, 6, picker=True)
        except RuntimeError:
            tap(find('Show roots', 10, picker=True))
            tap(find('Downloads', 10, picker=True))
            document = find(name, 20, picker=True)
        tap(document)
        if action == 'reject':
            find('无法使用此证书', 15)
            document_grants('invalid WebDAV CA')
            tap(find('返回', button=True))
            find('使用系统证书')
            print('Android WebDAV rejected certificate input', name, flush=True)
            return
        find('核对 WebDAV 证书', 20)
        document_grants('WebDAV CA preview')
        message = find('SHA-256', 10).get('text')
        assert fingerprint in ''.join(message.split()), 'Displayed certificate fingerprint differs'
        if action == 'cancel':
            tap(find('取消', button=True))
            find('使用系统证书')
            return
        tap(find('仅本次使用', button=True))
        find('仅本次使用所选 CA · '+fingerprint[:8], 15)

    def sync(status, pull=False, ca='issuer.pem', target=url):
        before = len(log.read_text().splitlines())
        form(pull)
        if ca:
            select(ca)
        for i, value in enumerate((target, endpoint['MMB_DAV_USER'], endpoint['MMB_DAV_PASSWORD'])):
            tap(find('WebDAV form', 15, field=i))
            adb('shell', 'input', 'text', value)
            if i < 2:
                assert find('WebDAV form', 15, field=i).get('text') == value
        tap(find('同步', button=True))
        if status is None:
            find('服务器证书验证失败', 35)
            tap(find('关闭', button=True))
            assert not any('/settings.mmb' in entry for entry in log.read_text().splitlines()[before:])
            print('Android WebDAV rejected', 'wrong hostname' if ca else 'untrusted CA', flush=True)
            return
        method = 'GET' if pull else 'PUT'
        expected = f'{method} /settings.mmb {status}'
        deadline = monotonic()+35
        while monotonic() < deadline:
            requests = log.read_text().splitlines()[before:]
            if expected in requests:
                print('Android WebDAV', expected, flush=True)
                if status == 412:
                    find('远端配置已变化', 15)
                    tap(find('关闭', button=True))
                # Apache can issue a weak ETag for a file younger than 1 s.
                sleep(2)
                return
            sleep(.3)
        raise RuntimeError((expected, requests))

    form()
    for name in ('leaf.pem', 'multiple.pem', 'large.pem'):
        select(name, 'reject')
    select('issuer.pem', 'cancel')
    select('issuer.der')
    tap(find('恢复系统证书', button=True))
    find('使用系统证书')
    tap(find('取消', button=True))
    assert not remote.exists()
    print('Android WebDAV checked fingerprint, cancel and restore defaults', flush=True)
    zoom(100, 125)
    sync(None, target=url.replace('127.0.0.1', 'localhost'))
    assert not remote.exists()
    sync(201)
    assert remote.read_bytes() == b'MMB/1\nhome=\nzoom=125\n'
    # Each form starts with system trust. Page services must also continue
    # rejecting this private test site after a successful custom-CA request.
    sync(None, ca=None)
    before = len(log.read_text().splitlines())
    visit(url)
    find('证书验证失败', 30)
    assert not any('/settings.mmb' in entry for entry in log.read_text().splitlines()[before:])
    tap(find('主页'))
    find('·  Mini Browser', 30)
    print('Android WebDAV CA did not change subsequent sync or page trust', flush=True)
    zoom(125, 150)
    sync(204, ca='issuer.der')
    assert remote.read_bytes() == b'MMB/1\nhome=\nzoom=150\n'
    updated = b'MMB/1\nhome=\nzoom=90\nbookmark=https://example.org/docs\n'
    remote.write_bytes(updated)
    sync(412)
    assert remote.read_bytes() == updated
    zoom(150)
    adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
    sync(200, pull=True)
    zoom(90)
    adb('shell', 'am', 'force-stop', package)
    start()
    find('·  Mini Browser', 100)
    zoom(90)
    tap(find('打开或删除书签'))
    find('https://example.org/docs')
    print('Apache WebDAV create, update, conflict and pull survived Android restart', flush=True)


def open_test_tab(slot, visit_number=1):
    tap(find('标签页'))
    tap(find('新建标签页'))
    find('·  Mini Browser', stop='页面已退出')
    visit(f'http://127.0.0.1:8765/tab/{slot}')
    find(f'·  Tab-{slot}-visit-{visit_number}', stop='Storage-error-')
    assert find('标签页').get('text') == str(slot+1)


def prepare_three_tabs(server):
    server.rotations = 0
    server.tab_visits = []
    server.confirming, server.moved = Event(), Event()
    visit('http://127.0.0.1:8765/rotate')
    find('·  Session-0')
    screen(False)
    first = processes()
    assert set(first) == {'host', 'page0'}
    open_test_tab(1)
    open_test_tab(2)
    return first


def reopen_tab(server, slow_exit):
    server.rotations = server.recoveries = 0
    visit('http://127.0.0.1:8765/rotate')
    find('·  Session-0')
    first = processes()
    assert set(first) == {'host', 'page0'}
    tabs = find('标签页')
    tap(tabs)
    add = find('新建标签页')
    tap(add)
    find('·  Mini Browser', stop='页面已退出')

    # Reuse the one-tab dialog coordinates. Dumping the view tree
    # between taps would wait for idle and miss the shutdown window.
    def press(node):
        x, y = center(node)
        return f'input tap {x} {y}'

    def since_close():
        events = adb('logcat', '-d', '--pid', first['host'], 'MiniBrowser:I', '*:S')
        _, closed, current = events.rpartition('Releasing page slot 1')
        assert closed, events
        return current

    def replace(old):
        tap(find('标签页'))
        close = find('关闭当前页')
        now = monotonic()
        adb('shell', f'{press(close)}; sleep .30; {press(tabs)}; sleep .65; {press(add)}')
        # A busy AVD may still be animating the dialog at the last tap.
        # Only touch a still-open dialog if no tab launch was requested.
        sleep(.3)
        events = since_close()
        if 'Binding page slot 1' not in events and 'Waiting for previous page in slot 1' not in events:
            print('New-tab dialog still opening, locating its button', flush=True)
            tap(find('新建标签页', 5))
        elapsed = monotonic()-now
        print('Close and reopen in', round(elapsed, 2), 'seconds, old PID', old, flush=True)
        if slow_exit:
            assert elapsed < 9
            assert adb('shell', 'pidof', package+':page1', check=False) == old

    seen = set()
    for trial in range(1, 4):
        visit('http://127.0.0.1:8765/recover')
        find(f'·  Visit-{trial}')
        before = processes()
        old = before['page1']
        assert before == dict(first, page1=old) and old not in seen
        seen.add(old)
        replace(old)
        find('·  Mini Browser', 75, stop='页面已退出')
        after = processes()
        assert after == dict(first, page1=after['page1']) and after['page1'] not in seen, after
        assert find('标签页').get('text') == '2'
        assert server.recoveries == trial
        if slow_exit:
            assert 'Holding retired second page' in adb('logcat', '-d', '--pid', old, 'MiniBrowser:I', '*:S')
            events = since_close()
            assert events.count('Waiting for previous page in slot 1') == 1, events
            assert events.count('Binding page slot 1') == 1, events
        print('Reopened with a fresh second page', after, flush=True)
    visit('http://127.0.0.1:8765/recover')
    find('·  Visit-4')
    if slow_exit:
        # A fourth replacement is cancelled before the old process dies.
        # A queued death callback must not bind a page for the closed tab.
        old = after['page1']
        replace(old)
        find('正在等待上一页退出', 6)
        adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
        assert adb('shell', 'pidof', package+':page1', check=False) == old
        find('·  Session-0')
        deadline = monotonic()+20
        while adb('shell', 'pidof', package+':page1', check=False):
            assert monotonic() < deadline, processes()
            sleep(.4)
        assert find('标签页').get('text') == '1'
        events = since_close()
        assert events.count('Waiting for previous page in slot 1') == 1, events
        assert 'Binding page slot 1' not in events, events
        after = first
        print('Closing the waiting tab cancelled its binding', flush=True)
    else:
        tap(find('标签页'))
        tap(find('1  ·  Session-0'))
    find('·  Session-0')
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Session-1')
    assert processes() == after and server.rotations == 1 and server.recoveries == 4
    print('Three rapid replacements, retained script and exact visit counts verified', flush=True)


def fourth_tab_startup(server):
    # Recreate the state immediately before the fourth service failed in
    # run 52617596882. Do not sleep, rotate or retry a failed launch.
    first = prepare_three_tabs(server)
    retained = processes()
    assert set(retained) == {'host', 'page0', 'page1', 'page2'}
    assert all(retained[key] == pid for key, pid in first.items())
    seen = set()
    for trial in range(1, 5):
        print('Starting fourth Android tab', trial, 'retained', retained, flush=True)
        open_test_tab(3, trial)
        current = processes()
        fourth = current['page3']
        assert current == dict(retained, page3=fourth) and fourth not in seen
        seen.add(fourth)
        assert server.tab_visits == ['/tab/1', '/tab/2'] + ['/tab/3']*trial
        tap(find('标签页'))
        tap(find('关闭当前页'))
        find('·  Tab-2-visit-1')
        deadline = monotonic()+20
        while processes() != retained:
            if monotonic() > deadline:
                raise RuntimeError(('Unexpected tabs after closing fourth page', processes()))
            sleep(.4)
        print('Fourth Android tab loaded and released', trial, fourth, flush=True)
    tap(find('标签页'))
    tap(find('1  ·  Session-0'))
    find('·  Session-0')
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Session-1')
    assert server.rotations == 1 and processes() == retained
    print('Four fresh fourth-page processes, original document and click verified', flush=True)


def sleep_tabs(server):
    root = 'http://127.0.0.1:8765'
    paths = ['/tab/1', '/tab/2', '/tab/3']
    server.reload_now, server.reloaded = Event(), Event()
    first = prepare_three_tabs(server)
    open_test_tab(3)

    def switch(label):
        tap(find('标签页'))
        tap(find(label))

    def confirm(action):
        tap(find('标签页'))
        tap(find('释放内存', button=True))
        find('休眠 3 个后台标签')
        find('未保存的表单')
        tap(find(action, button=True))

    switch('1  ·  Session-0')
    screen(False)
    before = memory('four-before-sleep')
    full = processes()
    confirm('取消')
    assert processes() == full and server.tab_visits == paths
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Session-1')
    confirm('休眠')
    deadline = monotonic()+20
    while processes() != first:
        if monotonic() > deadline:
            raise RuntimeError(('Background services still present', processes()))
        sleep(.4)
    assert find('标签页').get('text') == '4'
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Session-2')
    after = memory('after-sleep')
    assert after < before and server.rotations == 1
    tap(find('标签页'))
    for n in (1, 2, 3):
        find(f'{n+1}  ·  已休眠 · Tab-{n}-visit-1')
    tap(find('3  ·  已休眠 · Tab-2-visit-1'))
    find('此标签已释放内存')
    for landscape in (True, False):
        adb('shell', 'wm', 'user-rotation', 'lock', '1' if landscape else '0')
        screen(landscape, painted=False)
        find('此标签已释放内存')
        assert find('标签页').get('text') == '4'
        assert find('android.widget.EditText').get('text') == root+'/tab/2'
        assert processes() == first and server.tab_visits == paths
    print('Android sleeping tab retained across rotation without a request', flush=True)
    tap(find('重新访问', button=True))
    find('·  Tab-2-visit-2', 120, stop='Storage-error-')
    print('Android explicit revisit retained localStorage and cleared sessionStorage', flush=True)
    restored = processes()
    assert restored == dict(first, page2=restored['page2']) and restored['page2'] != full['page2']
    assert server.tab_visits == paths+['/tab/2']
    switch('1  ·  Session-2')
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Session-3')
    assert processes() == restored and server.rotations == 1
    # A confirmation for an old address must not unload a different page.
    tap(find('标签页'))
    tap(find('释放内存', button=True))
    find('休眠 1 个后台标签')
    server.confirming.set()
    assert server.moved.wait(15), 'Background page did not update its route'
    tap(find('休眠', button=True))
    switch('3  ·  Moved-while-confirming')
    find('·  Moved-while-confirming')
    assert find('android.widget.EditText').get('text') == root+'/kept'
    assert processes() == restored and server.tab_visits == paths+['/tab/2']
    print('Android stale sleep confirmation skipped the new address', flush=True)
    # Confirm two background tabs together. Only the unchanged one may
    # sleep when /kept reloads at the same URL under the dialog.
    switch('2  ·  已休眠 · Tab-1-visit-1')
    find('此标签已释放内存')
    tap(find('重新访问', button=True))
    find('·  Tab-1-visit-2', 120)
    mixed = processes()
    assert mixed == dict(restored, page1=mixed['page1']) and mixed['page1'] != full['page1']
    switch('1  ·  Session-3')
    find('·  Session-3')
    tap(find('标签页'))
    tap(find('释放内存', button=True))
    find('休眠 2 个后台标签')
    server.reload_now.set()
    assert server.reloaded.wait(20), 'Background reload did not finish'
    tap(find('休眠', button=True))
    tap(find('标签页'))
    find('2  ·  已休眠 · Tab-1-visit-2', 15)
    tap(find('3  ·  Reloaded-in-background', 15, stop='已休眠 · Reloaded-in-background'))
    find('·  Reloaded-in-background')
    assert find('android.widget.EditText').get('text') == root+'/kept'
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Draft-retained', stop='Draft-lost')
    assert processes() == restored and server.tab_visits == paths+['/tab/2', '/tab/1', '/kept']
    print('Android slept only the unchanged tab and preserved the reloaded document and draft', flush=True)
    print('Android manual tab sleep verified, PSS KiB before and after:', before, after,
          'requests', server.tab_visits, flush=True)


def packed_image(pid, minimum=1):
    deadline = monotonic() + 12
    while monotonic() < deadline:
        log = adb('logcat', '-d', '--pid', pid, 'MiniBrowser:I', '*:S')
        sizes = re.findall(r'Hidden frame bytes (\d+) packed (\d+)', log)
        if len(sizes) >= minimum:
            raw, packed = map(int, sizes[-1])
            assert 0 < packed <= min(raw//2, 1024*1024), (pid, raw, packed)
            print('Background bitmap PID, count, raw, packed', pid, len(sizes), raw, packed, flush=True)
            return raw, packed
        sleep(.3)
    raise RuntimeError(('No compressed background image', pid))


def retained_images(server):
    server.image_visits = []
    base = {1: (223, 68, 34), 2: (0, 136, 119)}
    colors = [(38, 75, 218), (245, 178, 19)]
    def check(n, clicks):
        find(f'·  Image-{n}-{clicks}', stop='Draft-lost')
        x, y = screen(False, expected=colors[(clicks-1)%2] if clicks else base[n])
        screen(False, sample=(int(x)//3, int(y)), expected=base[n])
        return x, y

    for n in (1, 2):
        if n == 2:
            both = new_tab()
            packed_image(both['page0'])
        visit(f'http://127.0.0.1:8765/image/{n}')
        adb('shell', 'input', 'tap', *check(n, 0))
        check(n, 1)
    for clicks in (1, 2):
        for n in (1, 2):
            tap(find('标签页'))
            tap(find(f'{n}  ·  Image-{n}-{clicks}'))
            adb('shell', 'input', 'tap', *check(n, clicks))
            check(n, clicks+1)
            packed_image(both[f'page{2-n}'], clicks + (n == 2))
            assert processes() == both
    assert server.image_visits == ['/image/1', '/image/2'], server.image_visits
    print('Four tab restores verified with independent pixels, live form fields and one request each', flush=True)


def page_heap(server):
    # Compare a long hide, a synthetic pressure signal and a quick return
    # in the same processes on the disposable emulator.
    server.heap_visits = 0
    server.dropped = {n: Event() for n in (1, 2, 3, 4)}
    visit('http://127.0.0.1:8765/heap')
    find('·  Heap-ready')
    pid = processes()['page0']

    def sample(label):
        report = adb('shell', 'dumpsys', 'meminfo', pid)
        pss = int(re.search(r'TOTAL PSS:\s*(\d+)', report)[1])
        swap = re.search(r'TOTAL SWAP PSS:\s*(\d+)', report)
        print('Heap page KiB', label, 'PID', pid, 'combined PSS', pss,
              'swap PSS', int(swap[1]) if swap else None, flush=True)
        return pss

    def switch(label):
        tap(find('标签页'))
        tap(find(label, stop='Heap-lost'))

    def reports(process):
        log = adb('logcat', '-d', '--pid', process, 'MiniBrowser:I', '*:S')
        rows = re.findall(r'Hidden V8 heap pressure=(\d) collected=(\d) used=(\d+)/(\d+) '
                          r'physical=(\d+)/(\d+) us=(\d+)', log)
        return [tuple(map(int, row)) for row in rows]

    sample('before')
    released = []
    for n in (1, 2):
        adb('shell', 'input', 'tap', *screen(False))
        find(f'·  Heap-live-{n}', stop='Heap-lost')
        if n == 1:
            adb('shell', 'am', 'send-trim-memory', package+':page0', 'RUNNING_LOW')
            sleep(1)
            assert not reports(pid), 'The foreground document was trimmed'
        sample(f'live-{n}')
        if n == 1:
            both = new_tab()
        else:
            switch('2  ·  Mini Browser')
            find('·  Mini Browser')
        assert server.dropped[n].wait(15), ('No hidden page receipt', n)
        hidden = sample(f'hidden-{n}')
        if n == 2:
            adb('shell', 'am', 'send-trim-memory', package+':page0', 'RUNNING_CRITICAL')
            # The pressure request should run without waiting for the idle
            # timer. Keep the page hidden past its deadline to catch duplicates.
            deadline = monotonic() + 8
            while len(reports(pid)) < 2 and monotonic() < deadline:
                sleep(.25)
            assert len(reports(pid)) == 2, ('No prompt trim after pressure', reports(pid))
        sleep(19)
        after = sample(f'settled-{n}')
        print('Hidden page combined PSS decrease KiB', n, hidden-after, flush=True)
        rows = reports(pid)
        print('Hidden V8 heap (pressure, collected, used before/after, physical before/after, us)', rows, flush=True)
        assert len(rows) == n and rows[-1][0] == n-1, rows
        _, collected, used, left, _, _, micros = rows[-1]
        assert micros >= 0 and (collected or used < 16*1024*1024), rows
        if n == 2:
            assert collected, rows
        released.append(used-left)
        switch(f'1  ·  Heap-rest-{n}')
        find(f'·  Heap-back-{n}', stop='Heap-lost')
        screen(False)
        assert processes() == both and server.heap_visits == 1
    # The other tab holds the small start page. Ordinary hiding must not
    # force a full collection there. The selected page remains untouched.
    sleep(17)
    small = reports(both['page1'])
    print('Small hidden page V8 heap', small, flush=True)
    assert small and all(row[:2] == (0, 0) for row in small), small
    assert reports(pid) == rows and max(released) >= 12*1024*1024, released
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Heap-live-3', stop='Heap-lost')
    # Time from before leaving the page until the document reports that
    # it is visible again. Wait beyond the original deadline while visible.
    tap(find('标签页'))
    target = find('2  ·  Mini Browser')
    left_at = monotonic()
    tap(target)
    assert server.dropped[3].wait(15), 'Missing third visibilitychange'
    switch('1  ·  Heap-rest-3')
    find('·  Heap-back-3', stop='Heap-lost')
    elapsed = monotonic() - left_at
    assert elapsed < 15, ('Missed the quick return window', elapsed)
    sleep(17)
    assert reports(pid) == rows, ('Trimmed after returning to foreground', reports(pid))
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Heap-live-4', stop='Heap-lost')
    assert processes() == both and server.heap_visits == 1
    print('Returned within %.2f s, no extra heap report after the deadline' % elapsed, flush=True)
    # Android rejects BACKGROUND for a foreground process. Let the activity
    # stop and wait for the actual document to acknowledge being hidden.
    adb('shell', 'input', 'keyevent', 'KEYCODE_HOME')
    assert server.dropped[4].wait(15), 'Missing activity stop visibilitychange'
    sleep(1)
    injected = reports(pid) == rows
    if injected:
        adb('shell', 'am', 'send-trim-memory', package+':page0', 'BACKGROUND')
    deadline = monotonic() + 8
    while len(reports(pid)) == len(rows) and monotonic() < deadline:
        sleep(.25)
    background = reports(pid)
    print('After Home, injected BACKGROUND:', injected, 'heap reports:', background, flush=True)
    assert background[:-1] == rows and background[-1][:2] == (1, 1), background
    start()
    find('·  Heap-back-4', stop='Heap-lost')
    adb('shell', 'input', 'tap', *screen(False))
    find('·  Heap-live-5', stop='Heap-lost')
    assert processes() == both and server.heap_visits == 1
    print('Kept live script, draft, original PID, pixels and one request after four restores', flush=True)


def compare_heap():
    current = processes()
    hidden = [f'page{n}' for n in range(3)]
    before, after = {}, {}
    first = memory('four-before-compact', allocated=before)
    for name in hidden:
        log = adb('logcat', '-d', '--pid', current[name], 'MiniBrowser:I', '*:S')
        assert 'Hidden frame bytes' not in log, ('Premature compaction', name)
    adb('shell', 'setprop', 'log.tag.MMBTestFrame', 'DEBUG')
    buffers = {name: packed_image(current[name]) for name in hidden}
    second = memory('four-after-compact', allocated=after)
    assert processes() == current
    freed = {name: before[name]-after[name] for name in current}
    print('Native heap allocated KiB before, after, decrease', before, after, freed, flush=True)
    print('Three background native heaps KiB', sum(before[k] for k in hidden),
          sum(after[k] for k in hidden), 'whole app combined PSS KiB', first, second, flush=True)
    for name, (raw, packed) in buffers.items():
        # Allow unrelated engine allocations but require a visible reduction
        # in each individual background process, not just in the total.
        assert freed[name]*1024 >= (raw-packed)//2, (name, before, after, raw, packed)
    assert find('·  History-branch-2').get('text').endswith('·  History-branch-2')


def stability(server, cycles):
    # Keep the first document and its original process alive across cycles.
    initial = processes()
    assert set(initial) == {'host', 'page0'}, initial
    server.rotations = 0
    visit('http://127.0.0.1:8765/rotate')
    find('Session-0')
    screen(False)
    if cycles > 1:
        original, pages = page_workers(initial['host'], 'page0')
        assert pages == initial
    baseline = memory('baseline')

    def application():
        with webapp.site() as port:
            adb('reverse', 'tcp:8767', f'tcp:{port}')
            visit('http://127.0.0.1:8767/app#limit')
            find('·  History-branch-2', 35)
            assert find('android.widget.EditText').get('text') == 'http://127.0.0.1:8767/branch'

    samples = []
    for cycle in range(1, cycles+1):
        fill_tabs(application)
        if cycles > 1:
            full, pages = page_workers(initial['host'], 'page0', 'page1', 'page2', 'page3')
            assert original < full and initial.items() <= pages.items()
        peak = memory(f'four-{cycle}')
        if os.environ['MMB_UI_SUITE'] == 'frameheap':
            compare_heap()
        if os.environ['MMB_UI_SUITE'] == 'memory':
            current = processes()
            sizes = [packed_image(current[f'page{n}']) for n in range(3)]
            print('Three hidden bitmaps raw and packed bytes', sum(r for r, _ in sizes),
                  sum(p for _, p in sizes), flush=True)
        close_extra_tabs()
        before = f'·  Session-{cycle-1}'
        assert find(before).get('text').endswith(before)
        adb('shell', 'input', 'tap', *screen(False))
        after = f'·  Session-{cycle}'
        assert find(after).get('text').endswith(after)
        sleep(3)
        if cycles > 1:
            assert page_workers(initial['host'], 'page0') == (original, initial)
        assert processes() == initial and server.rotations == 1, (initial, processes(), server.rotations)
        samples.append((peak, memory(f'after-close-{cycle}')))
    print(3*cycles, 'dynamic tabs opened and closed, original page still live. Four/one PSS KiB:',
          samples, flush=True)
    print('PSS KiB baseline, peak, first and last after close:',
          baseline, max(s[0] for s in samples), samples[0][1], samples[-1][1], flush=True)


def lifecycle(server):
    pid = adb('shell', 'pidof', package)
    page = processes()['page0']
    allocation = adb('logcat', '-d', '--pid', page, 'MiniBrowser:I', '*:S')
    assert re.search(r'Page shared memory allocator active count=1 size=\d+', allocation), allocation
    print('Android page anonymous shared memory allocator verified in PID', page, flush=True)
    server.rotations = 0
    url = 'http://127.0.0.1:8765/rotate'
    visit(url)
    find('Session-0')
    memory('one')
    for count, landscape in enumerate((False, True, False), 1):
        if count > 1:
            adb('shell', 'wm', 'user-rotation', 'lock', '1' if landscape else '0')
        x, y = screen(landscape)
        find('Session-'+str(count-1))
        adb('shell', 'input', 'tap', x, y)
        find('Session-'+str(count), 20)
        assert find('android.widget.EditText').get('text') == url
    adb('shell', 'input', 'keyevent', 'KEYCODE_HOME')
    sleep(2)
    focus = re.search(r'mCurrentFocus=Window\{([^}]+)\}', adb('shell', 'dumpsys', 'window'))
    assert focus and package not in focus[1], 'App did not leave the foreground'
    start()
    find('Session-3', 30)
    adb('shell', 'input', 'tap', *screen(False))
    find('Session-4', 20)
    assert adb('shell', 'pidof', package) == pid and server.rotations == 1
    print('Page pixels, rotation, live script and background resume verified', flush=True)
    def plain_page():
        visit('http://127.0.0.1:8765/page')
        find('Android-42')
    fill_tabs(plain_page)
    memory('four')
    close_extra_tabs()
    find('Session-4')
    adb('shell', 'input', 'tap', *screen(False))
    find('Session-5', 20)
    sleep(3)
    memory('after-close')
    print('Four live tabs and retained first page verified', flush=True)
    draft = 'https://example.org/unfinished'
    type_address(draft)
    adb('shell', 'wm', 'user-rotation', 'lock', '1')
    screen(True, painted=False)
    find('Session-5')
    field = find('android.widget.EditText')
    assert field.get('focused') == 'true' and field.get('text') == draft, field.attrib
    adb('shell', 'input', 'text', '42')
    assert find('android.widget.EditText').get('text') == draft+'42'
    assert server.rotations == 1
    print('Unsubmitted address and cursor survived rotation', flush=True)


assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
try:
    if os.getenv('MMB_UI_SUITE') == 'pageheap':
        adb('shell', 'setprop', 'log.tag.MiniBrowserHeap', 'DEBUG')
    if os.getenv('MMB_UI_SUITE') in ('frames', 'memory', 'frameheap'):
        adb('shell', 'setprop', 'log.tag.MiniBrowserFrames', 'DEBUG')
    if os.getenv('MMB_UI_SUITE') == 'frameheap':
        adb('shell', 'setprop', 'log.tag.MMBTestFrame', 'WARN')
    if os.getenv('MMB_UI_SUITE') in ('recovery', 'limits', 'closeguard', 'navguard', 'diskfull', 'trust',
                                      'upgrade', 'cookiestore', 'sitefiles', 'storage-long', 'storage-parallel',
                                      'stability', 'endurance', 'todomvc', 'todoburst', 'todoclip'):
        # Inspect only the disposable emulator's test profile and processes.
        # Keep the ordinary package unchanged and non-debuggable.
        prepare_profile_checks(adb)
    if os.getenv('MMB_UI_SUITE') == 'upgrade':
        import android_upgrade
        android_upgrade.exercise(sys.modules[__name__])
        sys.exit(0)
    if os.getenv('MMB_UI_SUITE') == 'wss':
        with TemporaryDirectory() as temp:
            root = Path(temp)
            key, cert = root/'key.pem', root/'root.pem'
            subprocess.run(['openssl', 'req', '-x509', '-nodes', '-newkey', 'rsa:2048',
                            '-keyout', key, '-out', cert, '-days', '1', '-subj', '/CN=localhost',
                            '-addext', 'subjectAltName=IP:127.0.0.1'], check=True, capture_output=True)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert, key)
            install_test_copy(root)
            start()
            find('0.1.0-dev  ·  Mini Browser', 100)
            socket_exchange(tls)
        sys.exit(0)
    if os.getenv('MMB_UI_SUITE') == 'dav':
        from apache_dav import apache
        with TemporaryDirectory() as temp, apache(Path(temp)) as endpoint:
            dav_round_trip(Path(temp), *endpoint)
        sys.exit(0)
    if os.getenv('MMB_UI_SUITE') in ('startup', 'slowexit', 'transfer', 'frameheap'):
        with TemporaryDirectory() as temp:
            install_test_copy(Path(temp))
    else:
        install_development(adb)
    if os.getenv('MMB_UI_SUITE') in ('todomvc', 'todoburst', 'todoclip'):
        import todomvc
        assert 'Success' in adb('install', '--no-streaming', os.path.join(os.environ['RUNNER_TEMP'], 'keyboard.apk'))
        start()
        find('0.1.0-dev  ·  Mini Browser', 100)
        todomvc.android(sys.modules[__name__], mode=os.environ['MMB_UI_SUITE'])
        sys.exit(0)
    if os.getenv('MMB_PUBLIC_SITES')=='true' or os.getenv('MMB_UI_SUITE') == 'trust':
        trust = os.getenv('MMB_UI_SUITE') == 'trust'
        start()
        find('0.1.0-dev  ·  Mini Browser',100)
        if trust:
            initial = system_root_files()
            first = processes()
            assert set(first) == {'host', 'page0'}
        for url, title in [('https://example.org/', 'Example Domain'),
                           ('https://www.iana.org/help/example-domains', 'Example Domains')]:
            if trust and title == 'Example Domains':
                pair = new_tab()
                assert set(pair) == {'host', 'page0', 'page1'} and first.items() <= pair.items()
            visit(url)
            heading = find('0.1.0-dev  ·  '+title,65)
            assert heading.get('text','').endswith('·  '+title)
            assert find('android.widget.EditText').get('text')==url
            print('Public Android HTTPS address and title verified',url,flush=True)
        if trust:
            assert processes() == pair
            final = system_root_files()
            assert not initial and not final, 'System roots should stay in memory'
            print('Two live Android page services loaded HTTPS without a shared certificate file', flush=True)
        sys.exit(0)
    with ThreadingHTTPServer(('127.0.0.1', 0), Page) as server:
        server.seen = server.submitted = False
        Thread(target=server.serve_forever, daemon=True).start()
        adb('reverse', 'tcp:8765', f'tcp:{server.server_port}')
        start()
        if os.getenv('MMB_UI_SUITE') == 'startup':
            retry_cold_start()
        else:
            find('0.1.0-dev  ·  Mini Browser', 100, stop='页面已退出')
        print('Native engine delivered start page title', flush=True)
        if os.getenv('MMB_UI_SUITE') == 'doubletap':
            assert 'Success' in adb('install', '--no-streaming', os.path.join(os.environ['RUNNER_TEMP'], 'keyboard.apk'))
            double_tap_page()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'storage-burst':
            storage_burst_check()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'embeds':
            storage_embeds_check()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'partitions':
            storage_partitions_check()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'contention':
            storage_contention_check()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') in ('closeguard', 'navguard'):
            storage_guard_check(os.getenv('MMB_UI_SUITE') == 'navguard')
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'diskfull':
            import android_diskfull
            android_diskfull.exercise(sys.modules[__name__])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'limits':
            storage_limits_check()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') in ('attachments', 'transfer'):
            if os.environ['MMB_UI_SUITE'] == 'transfer':
                transfer_checks()
            else:
                attachment_checks()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'coldstart':
            cold_starts(server)
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'pinch':
            pinch_page(server)
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'scroll':
            scroll_page(server)
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') in ('reopen', 'slowexit'):
            reopen_tab(server, os.environ['MMB_UI_SUITE'] == 'slowexit')
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'tabstart':
            fourth_tab_startup(server)
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'sleep':
            sleep_tabs(server)
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'pageheap':
            page_heap(server)
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'links':
            import tab_links
            tab_links.android(sys.modules[__name__])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'visibility':
            visibility_check()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'picker':
            file_picker_check()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'document-write':
            import android_document_write
            android_document_write.exercise(sys.modules[__name__])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'settings-read':
            import android_settings_read
            android_settings_read.exercise(sys.modules[__name__])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'documents':
            import android_documents
            android_documents.exercise(sys.modules[__name__])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') in ('formhistory', 'frameforms', 'uploads'):
            form_history_check()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'cookiehistory':
            reader_history()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') in ('cookiecontext', 'samesite'):
            if os.getenv('MMB_UI_SUITE') == 'samesite':
                from cookie_navigation import scenario
                stop = 'Policy-error-'
            else:
                from cookie_context import scenario
                stop = 'Context-error-'
            with scenario(reverse=adb) as rounds:
                for index, steps in enumerate(rounds):
                    if index:
                        reopen()
                    current = processes()
                    for url, title, *destination in steps:
                        visit(url)
                        find('·  '+title, 35, stop=stop)
                        address = find('android.widget.EditText').get('text')
                        assert address == (destination[0] if destination else url), address
                        assert processes() == current
                        print('Android cookie context', url, title, flush=True)
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'sitefiles':
            import android_cookie_store
            android_cookie_store.storage_files(sys.modules[__name__])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'cookiestore':
            import android_cookie_store
            android_cookie_store.exercise(sys.modules[__name__])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'preferences':
            import preferences
            with preferences.site() as reader:
                adb('reverse', 'tcp:8767', f'tcp:{reader.server_port}')
                url = 'http://127.0.0.1:8767/reader/start'
                visit(url)
                find('·  Prefs-OK', 35, stop='Prefs-error-')
                assert find('android.widget.EditText').get('text') == url
                visit('http://127.0.0.1:8767/reader/book')
                find('·  Chapter-OK', 35, stop='Chapter-error-')
                assert find('android.widget.EditText').get('text') == 'http://127.0.0.1:8767/reader/next'
            reader_profile()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'storage-parallel':
            import android_parallel_storage
            android_parallel_storage.exercise(sys.modules[__name__])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'storage-long':
            import android_storage
            android_storage.exercise(sys.modules[__name__])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'storage':
            storage()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'startup':
            slow_start(server)
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'stop':
            import android_stop
            android_stop.exercise(sys.modules[__name__])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'recovery':
            recovery(server)
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'websocket':
            socket_exchange()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'history':
            history()
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') in ('modules', 'streaming'):
            initial = processes()
            with webapp.site(repeats=40, split=os.environ['MMB_UI_SUITE']=='streaming') as port:
                adb('reverse', 'tcp:8767', f'tcp:{port}')
                visit('http://127.0.0.1:8767/app?step=1')
                find('·  Completed-40', 240, stop='·  Stopped-')
                assert processes() == initial
                memory('after-modules')
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'frames':
            retained_images(server)
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') in ('memory', 'stability', 'endurance', 'frameheap'):
            stability(server, {'memory': 1, 'frameheap': 1, 'stability': 4, 'endurance': 12}[os.environ['MMB_UI_SUITE']])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') in ('ime', 'selection', 'keyorder', 'clipboard', 'shortcuts'):
            chinese_input(server, os.environ['MMB_UI_SUITE'])
            server.shutdown()
            sys.exit(0)
        if os.getenv('MMB_UI_SUITE') == 'lifecycle':
            lifecycle(server)
            server.shutdown()
            sys.exit(0)
        visit('http://127.0.0.1:8765/page')
        find('Android-42')
        assert server.seen
        print('HTTP navigation and script title passed', flush=True)
        # Compute the center of the content from visible controls, independent
        # of screen density and status/navigation bar insets.
        left, footer = center(find('后退'))
        right, top = center(find('访问'))
        adb('shell', 'input', 'tap', str((left+right)//2), str((top+footer)//2))
        find('Touch-49', 25)
        print('Touch reached Blink and updated the title', flush=True)
        tap(find('菜单'))
        tap(find('添加当前页到书签'))
        tap(find('菜单'))
        tap(find('打开或删除书签'))
        find('http://127.0.0.1:8765/page')
        if os.getenv('MMB_UI_SUITE') == 'profile':
            profile_round_trip()
            server.shutdown()
            sys.exit(0)
        adb('shell', 'am', 'force-stop', package)
        start()
        find('·  Mini Browser', 100)
        tap(find('菜单'))
        tap(find('打开或删除书签'))
        saved = find('http://127.0.0.1:8765/page')
        print('Bookmark survived process restart', flush=True)
        tap(saved)
        tap(find('访问'))
        find('Android-42')
        left, footer = center(find('后退'))
        right, top = center(find('访问'))
        x, y = str((left+right)//2), str((top+footer)//2)
        adb('shell', 'input', 'swipe', x, str((top+3*footer)//4), x, str((3*top+footer)//4), '450')
        find('Scrolled-OK', 25)
        print('Reopened bookmark and verified DOM scroll position', flush=True)
        visit('http://127.0.0.1:8765/form')
        find('Form-ready')
        adb('shell', 'input', 'tap', x, y)
        find('Field-focused', 25)
        adb('shell', 'input', 'text', 'mmb43')
        find('Typed-mmb43-end', 20)
        adb('shell', 'input', 'keyevent', 'KEYCODE_DEL')
        find('Typed-mmb4-end', 20)
        adb('shell', 'input', 'text', '2')
        find('Typed-mmb42-end', 20)
        adb('shell', 'input', 'keyevent', 'KEYCODE_ENTER')
        find('已提交-42', 25)
        assert server.submitted == 'mmb42'
        print('Editing, deletion, form submission and UTF-8 navigation passed', flush=True)
        tap(find('后退'))
        find('Form-ready', 25)
        tap(find('前进'))
        find('已提交-42', 25)
        print('Back and forward reached both documents', flush=True)
        # No listener on this second emulator port until the retry.
        visit('http://127.0.0.1:8766/page')
        find('访问失败', 25)
        retry = find('重新访问')
        server.seen = False
        adb('reverse', 'tcp:8766', f'tcp:{server.server_port}')
        tap(retry)
        find('Android-42', 25)
        assert server.seen
        tap(find('菜单'))
        tap(find('最近访问'))
        find('http://127.0.0.1:8766/page')
        find('http://127.0.0.1:8765/submit?q=mmb42')
        tap(find('清空列表'))
        tap(find('菜单'))
        tap(find('最近访问'))
        find('本次会话暂无访问记录', 5)
        print('Failed address, retry against live server and session list passed', flush=True)
        tap(find('关闭'))
        visit('http://127.0.0.1:8765/attachment')
        find('131072 字节', 25)
        tap(find('选择保存位置'))
        find('download.bin', 30, picker=True)
        tap(find('Save', 25, picker=True))
        find('菜单', 25)
        verify_saved_file('download.bin', bytes(range(256))*512)
        print('Android system picker saved and verified all 131072 bytes', flush=True)
        visit('http://127.0.0.1:8765/page')
        find('Android-42')
        adb('shell','input','tap',x,y)
        find('Touch-49',25)
        tap(find('标签页'))
        tap(find('新建标签页'))
        find('·  Mini Browser',40)
        visit('http://127.0.0.1:8765/form')
        find('Form-ready',25)
        tap(find('标签页'))
        tap(find('1  ·  Touch-49'))
        find('0.1.0-dev  ·  Touch-49',20)
        adb('shell','input','tap',x,y)
        find('Touch-50',20)
        tap(find('标签页'))
        tap(find('关闭当前页'))
        find('0.1.0-dev  ·  Form-ready',25)
        sleep(3)
        adb('shell','input','tap',x,y)
        find('Field-focused',20)
        print('Live tab state, switching, close and retained input verified',flush=True)
        history()
        server.shutdown()
except Exception:
    print('App processes at failure', processes(), flush=True)
    if os.getenv('MMB_UI_SUITE') == 'coldstart':
        # Observe an occluded browser without dismissing system dialogs
        # or accepting a title from a hidden window as a passing result.
        windows = adb('shell', 'dumpsys', 'window', check=False)
        for line in windows.splitlines():
            if 'mCurrentFocus=' in line or 'mFocusedApp=' in line:
                print('Cold-start focus', line.strip(), flush=True)
        power = adb('shell', 'dumpsys', 'power', check=False)
        for line in power.splitlines():
            if 'mWakefulness=' in line:
                print('Cold-start power', line.strip(), flush=True)
    for pid in pids:
        print(adb('logcat', '--pid', pid, '-d', '-t', '180', check=False))
    raise
finally:
    print(adb('logcat', '-d', 'MiniBrowser:I', '*:S', check=False), flush=True)
    try:
        crashes = adb('logcat', '-b', 'crash', '-v', 'threadtime', '-d', '-t', '512', check=False)
        report = list(native_reports(crashes, package))
        if report:
            print('::warning::Native browser crash recorded on the disposable emulator')
            print(*report, sep='\n', flush=True)
            if any('fault addr 0x' in line for line in report):
                try:
                    prepare_profile_checks(adb)
                    describe_faults(adb, report)
                except (OSError, subprocess.SubprocessError, RuntimeError, ValueError):
                    print('Emulator fault region unavailable', flush=True)
    except (OSError, subprocess.SubprocessError):
        print('Native crash log unavailable', flush=True)
    mappings = adb('reverse', '--list', check=False)
    if os.getenv('MMB_UI_SUITE') in ('scroll', 'pinch', 'doubletap', 'todomvc', 'todoburst', 'todoclip'):
        adb('uninstall', keyboard, check=False)
    if os.getenv('MMB_UI_SUITE') in ('documents', 'settings-read', 'document-write'):
        print(adb('logcat', '-d', 'MMBDocuments:I', '*:S', check=False), flush=True)
        adb('uninstall', 'org.minibrowser.mmb.testdocs', check=False)
    for port in ('tcp:8769', 'tcp:8768', 'tcp:8767', 'tcp:8766', 'tcp:8765'):
        if any(line.split()[-2:-1] == [port] for line in mappings.splitlines()):
            adb('reverse', '--remove', port, check=False)
    adb('uninstall', package, check=False)
