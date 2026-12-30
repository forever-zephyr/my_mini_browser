"""Keyboard input for the focused browser on a disposable Windows runner."""
import ctypes as ct
from ctypes import wintypes as wt
from http.server import BaseHTTPRequestHandler
import os
from time import monotonic, sleep


colors = {'one': (202, 230, 244), 'two': (238, 218, 195), 'slow': (196, 240, 209)}


class Editor(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ('/one', '/two', '/slow'):
            return self.send_error(404)
        self.server.visits.append(self.path)
        if self.path == '/slow':
            self.server.started.set()
            if not self.server.resume.wait(20):
                return self.send_error(504)
        body = f'''<!doctype html><style>html {{background: rgb{colors[self.path[1:]]}}}</style>
        <input id="draft" autofocus><script>
          const field = document.getElementById('draft');
          const events = ['keydown', 'keypress', 'keyup', 'beforeinput', 'input'];
          const counts = Array(events.length).fill(0);
          function report() {{
            document.title = 'Editor-{self.path[1:]}-[' + field.value + ']' +
              ' active=' + (document.activeElement === field) + ' focus=' + document.hasFocus() +
              ' events=' + counts.join('/');
          }}
          window.onload = () => {{
            field.focus();
            events.forEach((name, i) => document.addEventListener(name, () => {{
              counts[i]++; report();
            }}));
            // Confirm the editor has had a frame to paint before interacting.
            requestAnimationFrame(() => requestAnimationFrame(() => {{
              window.onfocus = window.onblur = report;
              report();
            }}));
          }};
        </script>'''.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class GuiThread(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('flags', wt.DWORD), ('active', wt.HWND),
                ('focus', wt.HWND), ('capture', wt.HWND), ('menu', wt.HWND),
                ('move', wt.HWND), ('caret', wt.HWND), ('rect', wt.RECT)]


class Key(ct.Structure):
    _fields_ = [('vk', wt.WORD), ('scan', wt.WORD), ('flags', wt.DWORD),
                ('time', wt.DWORD), ('extra', ct.c_size_t)]


class Mouse(ct.Structure):
    _fields_ = [('x', wt.LONG), ('y', wt.LONG), ('data', wt.DWORD), ('flags', wt.DWORD),
                ('time', wt.DWORD), ('extra', ct.c_size_t)]


class Payload(ct.Union):
    _fields_ = [('key', Key), ('mouse', Mouse)]


class Input(ct.Structure):
    _fields_ = [('kind', wt.DWORD), ('data', Payload)]


class Keyboard:
    def __init__(self, user, main):
        if os.getenv('GITHUB_ACTIONS') != 'true' or os.getenv('RUNNER_ENVIRONMENT') != 'github-hosted':
            raise RuntimeError('Keyboard test requires a disposable hosted runner')
        self.main, self.user = main, user
        user.GetGUIThreadInfo.argtypes = [wt.DWORD, ct.POINTER(GuiThread)]
        user.GetForegroundWindow.restype = wt.HWND
        user.SetForegroundWindow.argtypes = [wt.HWND]
        user.SendInput.argtypes = [wt.UINT, ct.POINTER(Input), ct.c_int]
        user.SendInput.restype = wt.UINT
        user.GetWindow.argtypes = [wt.HWND, wt.UINT]
        user.GetWindow.restype = wt.HWND
        user.GetDC.argtypes = [wt.HWND]
        user.GetDC.restype = wt.HDC
        user.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
        self.gdi = ct.WinDLL('gdi32', use_last_error=True)
        self.gdi.GetPixel.argtypes = [wt.HDC, ct.c_int, ct.c_int]
        self.gdi.GetPixel.restype = wt.DWORD

    def painted(self, control, name):
        # An animation callback can run before the compositor presents a new
        # document. Sample a single known point of the browser child itself.
        if not control or not self.user.IsWindowVisible(control):
            return False
        dc = self.user.GetDC(control)
        if not dc:
            raise ct.WinError(ct.get_last_error())
        try:
            pixel = self.gdi.GetPixel(dc, 80, 80)
        finally:
            self.user.ReleaseDC(control, dc)
        rgb = tuple((pixel >> shift) & 255 for shift in (0, 8, 16))
        if pixel == 0xffffffff or any(abs(a-b) > 7 for a,b in zip(rgb, colors[name])):
            return False
        print('Win32 editor painted', name, rgb, flush=True)
        return True

    def focus(self):
        info = GuiThread(ct.sizeof(GuiThread))
        if (self.user.GetForegroundWindow() == self.main and
                self.user.GetGUIThreadInfo(0, ct.byref(info)) and info.active == self.main):
            return info.focus
        return None

    def activate(self):
        if self.user.GetForegroundWindow() == self.main:
            return
        # Only request activation of the browser that the test launched.
        # Restoring the correct child is up to the application.
        foreground = self.user.GetForegroundWindow()
        name = ct.create_unicode_buffer(80)
        if foreground:
            self.user.GetClassNameW(foreground, name, len(name))
        print('Win32 focus changed to', name.value or 'none', 'browser activation',
              bool(self.user.SetForegroundWindow(self.main)), flush=True)

    def send(self, target, sequence):
        if self.user.GetForegroundWindow() != self.main:
            self.activate()
            deadline = monotonic() + 3
            while self.focus() != target and monotonic() < deadline:
                sleep(.05)
        if not target or self.focus() != target:
            print('Win32 focus before input: foreground', self.user.GetForegroundWindow() == self.main,
                  'host', self.focus() == self.main, flush=True)
            raise RuntimeError('Browser control lost focus before input')
        events = (Input * len(sequence))(*sequence)
        if self.user.SendInput(len(events), events, ct.sizeof(Input)) != len(events):
            raise ct.WinError(ct.get_last_error())

    def press(self, target, key, ctrl=False):
        keys = ([17] if ctrl else []) + [ord(key) if isinstance(key, str) else key]
        sequence = [Input(1, Payload(key=Key(vk, 0, flags)))
                    for flags, order in ((0, keys), (2, reversed(keys))) for vk in order]
        self.send(target, sequence)
        print('Win32 input', ('Ctrl+' if ctrl else '') + str(key), flush=True)

    def type_text(self, target, text):
        # KEYEVENTF_UNICODE passes UTF-16 code units independently of layout.
        raw = text.encode('utf-16-le')
        units = (wt.WORD * (len(raw)//2)).from_buffer_copy(raw)
        self.send(target, [Input(1, Payload(key=Key(0, unit, flags)))
                           for unit in units for flags in (4, 6)])
        print('Win32 input Unicode units', len(units), flush=True)
