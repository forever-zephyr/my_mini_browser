"""UI smoke check on the fresh Actions AVD only. No device discovery."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from time import monotonic, sleep
import os
import re
import subprocess
import xml.etree.ElementTree as ET

if os.getenv('GITHUB_ACTIONS') != 'true' or os.getenv('ANDROID_SERIAL') != 'emulator-5554':
    raise SystemExit('This check needs the disposable Actions emulator')
package = 'org.minibrowser.mmb.dev'


def adb(*args, check=True):
    return subprocess.run(['adb', '-s', 'emulator-5554', *args], check=check,
                          stdout=subprocess.PIPE, text=True, timeout=60).stdout.strip()


def find(label, timeout=60):
    deadline = monotonic() + timeout
    texts = []
    while monotonic() < deadline:
        if not adb('shell', 'pidof', package, check=False):
            raise RuntimeError('Browser process exited')
        dump = adb('exec-out', 'uiautomator', 'dump', '/dev/tty', check=False)
        if '<hierarchy' in dump and '</hierarchy>' in dump:
            root = ET.fromstring(dump[dump.index('<hierarchy'):dump.index('</hierarchy>') + 12])
            nodes = [n for n in root.iter('node') if n.get('package') == package]
            texts = [n.get('text') for n in nodes]
            for node in nodes:
                if label in node.get('text', '') or label in (node.get('content-desc'), node.get('class')):
                    return node
        sleep(1)
    raise RuntimeError((label, texts))


def center(node):
    x, y, r, b = map(int, re.findall(r'\d+', node.get('bounds')))
    return (x+r)//2, (y+b)//2


def tap(node):
    x, y = center(node)
    adb('shell', 'input', 'tap', str(x), str(y))


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/page':
            return self.send_error(404)
        self.server.seen = True
        body = (b'<!doctype html><style>html{background:#008877}</style><p>Mobile</p>'
                b'<script>document.title="Android-"+(6*7);'
                b'document.onclick=()=>{document.title="Touch-"+(7*7)}</script>')
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


pids = set()


def start():
    print(adb('shell', 'am', 'start', '-W', '-n', package+'/.Browser'), flush=True)
    pids.update(adb('shell', 'pidof', package, check=False).split())


assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
assert 'Success' in adb('install', '--no-streaming', 'MiniBrowser-dev.apk')
try:
    with HTTPServer(('127.0.0.1', 0), Page) as server:
        server.seen = False
        Thread(target=server.serve_forever, daemon=True).start()
        adb('reverse', 'tcp:8765', f'tcp:{server.server_port}')
        start()
        find('0.1.0-dev  ·  Mini Browser', 100)
        print('Native engine delivered start page title', flush=True)
        tap(find('android.widget.EditText'))
        adb('shell', 'input', 'text', 'http://127.0.0.1:8765/page')
        tap(find('访问'))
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
        adb('shell', 'am', 'force-stop', package)
        start()
        find('·  Mini Browser', 100)
        tap(find('菜单'))
        tap(find('打开或删除书签'))
        find('http://127.0.0.1:8765/page')
        print('Bookmark survived process restart', flush=True)
        server.shutdown()
except Exception:
    for pid in pids:
        print(adb('logcat', '--pid', pid, '-d', '-t', '180', check=False))
    print(adb('logcat', '-d', 'MiniBrowser:E', '*:S', check=False))
    print(adb('logcat', '-b', 'crash', '-d', '-t', '100', check=False))
    raise
finally:
    adb('reverse', '--remove', 'tcp:8765', check=False)
    adb('uninstall', package, check=False)
