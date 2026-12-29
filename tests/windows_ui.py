"""Exercise the packaged Win32 browser and its native Save As dialog in Actions."""
import ctypes as ct
from ctypes import wintypes as wt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
import webapp

if sys.platform != 'win32' or os.getenv('GITHUB_ACTIONS') != 'true':
    raise SystemExit('Requires a disposable Windows Actions runner')

user = ct.WinDLL('user32', use_last_error=True)
enum_proc = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user.EnumWindows.argtypes = [enum_proc, wt.LPARAM]
user.EnumChildWindows.argtypes = [wt.HWND, enum_proc, wt.LPARAM]
user.GetWindowThreadProcessId.argtypes = [wt.HWND, ct.POINTER(wt.DWORD)]
user.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ct.c_int]
user.GetDlgItem.argtypes = [wt.HWND, ct.c_int]
user.GetDlgItem.restype = wt.HWND
user.GetDlgCtrlID.argtypes = [wt.HWND]
user.IsWindowVisible.argtypes = [wt.HWND]
user.IsWindowEnabled.argtypes = [wt.HWND]
user.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM,
                                     wt.UINT, wt.UINT, ct.POINTER(ct.c_size_t)]
user.SendMessageTimeoutW.restype = wt.LPARAM
WM_SETTEXT, WM_GETTEXT, WM_CLOSE, WM_KEYDOWN, WM_CHAR, BM_CLICK = 12, 13, 16, 256, 258, 245
IDOK, IDCANCEL, IDYES = 1, 2, 6
payload = bytes(range(256)) * 512


def send(hwnd, msg, wparam, buffer):
    result = ct.c_size_t()
    if not user.SendMessageTimeoutW(hwnd, msg, wparam, ct.addressof(buffer), 2, 3000, ct.byref(result)):
        raise ct.WinError(ct.get_last_error())
    return result.value


def text(hwnd):
    buf = ct.create_unicode_buffer(1024)
    send(hwnd, WM_GETTEXT, len(buf), buf)
    return buf.value


def post(hwnd, msg, key=0):
    if not hwnd or not user.PostMessageW(hwnd, msg, key, 0):
        raise ct.WinError(ct.get_last_error())


def windows(parent, kind):
    found = []

    @enum_proc
    def collect(hwnd, _):
        pid = wt.DWORD()
        user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
        if pid.value == app.pid and user.IsWindowVisible(hwnd):
            name = ct.create_unicode_buffer(128)
            user.GetClassNameW(hwnd, name, len(name))
            if name.value == kind:
                found.append(hwnd)
        return True

    if parent:
        user.EnumChildWindows(parent, collect, 0)
    else:
        user.EnumWindows(collect, 0)
    return found


def wait(label, condition):
    deadline = monotonic() + 25
    while monotonic() < deadline:
        if app.poll() is not None:
            raise RuntimeError((label, 'Browser exited', app.returncode))
        result = condition()
        if result:
            return result
        sleep(0.15)
    raise TimeoutError((label, [text(h) for h in windows(None, '#32770')]))


def find(parent, kind, label):
    return wait(label, lambda: next((h for h in windows(parent, kind) if label in text(h)), None))


def filename_control(dialog):
    # The Explorer dialog can hide known extensions. Its classic file-name
    # combo has id cmb13 (0x47c), or the edit control itself has id edt1.
    edits = windows(dialog, 'Edit')
    if not edits:
        return None
    for combo in windows(dialog, 'ComboBox'):
        if user.GetDlgCtrlID(combo) == 0x47c:
            children = windows(combo, 'Edit')
            if len(children) == 1:
                return children[0]
    return next((edit for edit in edits if user.GetDlgCtrlID(edit) == 0x480 or
                 text(edit).casefold() in ('download', 'download.bin')), None)


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ('/cancel', '/save'):
            return self.send_error(404)
        self.server.requests.append(self.path)
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Disposition', 'attachment; filename="from-server.bin"')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


with TemporaryDirectory() as temp, ThreadingHTTPServer(('127.0.0.1', 0), Page) as server:
    server.requests = []
    Thread(target=server.serve_forever, daemon=True).start()
    target = Path(temp) / '用户指定的文件.bin'
    app = subprocess.Popen([str(Path(sys.argv[1]).resolve())], cwd=temp,
                           env=dict(os.environ, LOCALAPPDATA=temp))
    try:
        main = find(None, 'MiniBrowserHost', '新标签页')
        field = find(main, 'Edit', '')
        for path in ('/cancel', '/save'):
            url = f'http://127.0.0.1:{server.server_port}{path}'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            assert text(field) == url
            post(field, WM_KEYDOWN, 13)
            prompt = find(None, '#32770', 'My Mini Browser')
            find(prompt, 'Static', '131072')
            post(user.GetDlgItem(prompt, IDYES), BM_CLICK)
            dialog = find(None, '#32770', '保存附件')
            try:
                name = wait('file name control', lambda: filename_control(dialog))
            except TimeoutError:
                for kind in ('Edit', 'ComboBox', 'ComboBoxEx32', 'Button', 'DirectUIHWND'):
                    print(kind, [(user.GetDlgCtrlID(h), ascii(text(h))) for h in windows(dialog, kind)])
                raise
            print('File name control', user.GetDlgCtrlID(name), ascii(text(name)), flush=True)
            # Let the shell combo receive edit notifications for the chosen
            # path. Setting just the nested edit's text can leave the combo
            # pointing at its original selection.
            assert send(name, WM_SETTEXT, 0, ct.create_unicode_buffer(''))
            for char in str(target):
                post(name, WM_CHAR, ord(char))
            wait('typed Unicode path', lambda: text(name) == str(target))
            post(user.GetDlgItem(dialog, IDCANCEL if path == '/cancel' else IDOK), BM_CLICK)
            wait('return to browser', lambda: user.IsWindowEnabled(main) and not windows(None, '#32770'))
            if path == '/cancel':
                assert not target.exists()
            else:
                try:
                    wait('attachment on disk', target.is_file)
                except TimeoutError:
                    print('Files in test directory', [ascii(p.name) for p in Path(temp).iterdir()])
                    raise
                assert target.read_bytes() == payload
        assert server.requests == ['/cancel', '/save'], server.requests
        assert not (Path(temp) / 'from-server.bin').exists()
        with webapp.site() as port:
            url = f'http://127.0.0.1:{port}/app'
            assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
            post(field, WM_KEYDOWN, 13)
            wait('application title', lambda: webapp.title in text(main))
            basket = f'http://127.0.0.1:{port}/basket/42'
            wait('pushState address', lambda: text(field) == basket)
            for control, title, address in [(100, 'Items-back', url), (101, 'Basket-forward', basket)]:
                button = user.GetDlgItem(main, control)
                assert button and user.IsWindowEnabled(button), (control, text(field))
                post(button, BM_CLICK)
                wait(title, lambda: title in text(main) and text(field) == address)
                print('Win32 same-document history verified', title, address, flush=True)
        for fragment, expected in webapp.routes:
            with webapp.site() as port:
                url = f'http://127.0.0.1:{port}/app{fragment}'
                assert send(field, WM_SETTEXT, 0, ct.create_unicode_buffer(url))
                post(field, WM_KEYDOWN, 13)
                target_path = '/branch' if fragment == '#limit' else '/basket/42'
                target_url = f'http://127.0.0.1:{port}{target_path}'
                wait(expected, lambda: expected in text(main) and text(field) == target_url)
                print('Win32 scripted history verified', expected, target_path, flush=True)
        post(main, WM_CLOSE)
        assert app.wait(timeout=15) == 0
        print('Win32 address bar, cancel, Save As, Unicode path, 131072 bytes and clean exit verified')
    finally:
        if app.poll() is None:
            app.kill()
            app.wait(timeout=10)
        server.shutdown()
