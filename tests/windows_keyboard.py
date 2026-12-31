"""Keyboard input for the focused browser on a disposable Windows runner."""
import ctypes as ct
from ctypes import wintypes as wt
from http.server import BaseHTTPRequestHandler
import os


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
          // The second editor handles Ctrl+A itself. A host-side select-all
          // shortcut would incorrectly bypass the page's cancellation.
          if (location.pathname === '/two') field.addEventListener('keydown', e => {{
            if (e.ctrlKey && e.keyCode === 65) e.preventDefault();
          }});
          const events = ['keydown', 'keypress', 'keyup', 'beforeinput', 'input'];
          const counts = Array(events.length).fill(0);
          let down = '', pair = '';
          if (location.pathname === '/slow') {{
            const named = e => e.keyCode + ':' + e.key + '/' + e.code + '@' + e.location;
            document.addEventListener('keydown', e => {{
              if (field.value !== 'e') return;
              down = named(e);
              e.preventDefault();
            }});
            document.addEventListener('keyup', e => {{
              if (!down) return;
              pair = down + '>' + named(e);
              down = '';
            }});
          }}
          function report() {{
            document.title = 'Editor-{self.path[1:]}-[' + field.value + ']' +
              ' active=' + (document.activeElement === field) + ' focus=' + document.hasFocus() +
              ' events=' + counts.join('/') + ' pair=' + pair;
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


def named_keys(keyboard, control, title, wait):
    # Expect both edges of each real key. Run the entire set before
    # reporting mismatches so a single broken mapping cannot mask another.
    keys = {113: 'F2', 117: 'F6', 37: 'ArrowLeft', 39: 'ArrowRight',
            38: 'ArrowUp', 40: 'ArrowDown', 36: 'Home', 35: 'End',
            33: 'PageUp', 34: 'PageDown', 45: 'Insert', 46: 'Delete',
            8: 'Backspace', 13: 'Enter', 27: 'Escape'}
    errors = {}
    for vk, name, scan in ([(vk, name, None) for vk, name in keys.items()] +
                           [(37, 'ArrowLeft', 0xe04b), (13, 'Enter', 0x001c),
                            (27, 'Escape', 0x0001), (13, 'NumpadEnter', 0xe01c)]):
        if scan is None:
            keyboard.press(control, vk)
        else:
            keyboard.scan(control, scan)
        label = wait('named key ' + name, lambda: title() if f' pair={vk}:' in title() else None)
        actual = label.split(' pair=')[-1]
        expected = f'{vk}:{keys[vk]}/{name}@{3 if name == "NumpadEnter" else 0}'
        source = 'VK' if scan is None else hex(scan)
        print('Win32 DOM key', name, source, ascii(actual), flush=True)
        if actual != expected + '>' + expected or 'Editor-slow-[e]' not in label:
            errors[name + ' ' + source] = actual
    assert not errors, ascii(errors)
    print('Verified Win32 key, code and location for', len(keys), 'virtual keys and 4 scan codes', flush=True)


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

    def painted(self, control, name, expected=None):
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
        if pixel == 0xffffffff or any(abs(a-b) > 7 for a,b in zip(rgb, expected or colors[name])):
            return False
        print('Win32 editor painted', name, rgb, flush=True)
        return True

    def focus(self):
        info = GuiThread(ct.sizeof(GuiThread))
        if (self.user.GetForegroundWindow() == self.main and
                self.user.GetGUIThreadInfo(0, ct.byref(info)) and info.active == self.main):
            return info.focus
        return None

    def menu_open(self, owner):
        info = GuiThread(ct.sizeof(GuiThread))
        tid = self.user.GetWindowThreadProcessId(owner, None)
        if not tid or not self.user.GetGUIThreadInfo(tid, ct.byref(info)):
            raise ct.WinError(ct.get_last_error())
        return bool(info.flags & 4) and info.menu == owner  # GUI_INMENUMODE

    def send(self, target, sequence):
        if not target or self.focus() != target:
            print('Win32 focus before input: foreground', self.user.GetForegroundWindow() == self.main,
                  'host', self.focus() == self.main, flush=True)
            raise RuntimeError('Browser control lost focus before input')
        events = (Input * len(sequence))(*sequence)
        if self.user.SendInput(len(events), events, ct.sizeof(Input)) != len(events):
            raise ct.WinError(ct.get_last_error())

    def press(self, target, key, ctrl=False, shift=False):
        keys = ([17] if ctrl else []) + ([16] if shift else []) + [ord(key) if isinstance(key, str) else key]
        # The dedicated navigation block sends E0-prefixed scan codes.
        extended = {33, 34, 35, 36, 37, 38, 39, 40, 45, 46}
        sequence = [Input(1, Payload(key=Key(vk, 0, flags | int(vk in extended))))
                    for flags, order in ((0, keys), (2, reversed(keys))) for vk in order]
        self.send(target, sequence)
        label = {8: 'Backspace', 9: 'Tab', 13: 'Enter'}.get(key, str(key))
        print('Win32 input', ('Ctrl+' if ctrl else '') + ('Shift+' if shift else '') + label, flush=True)

    def scan(self, target, scan):
        # KEYEVENTF_SCANCODE, plus KEYEVENTF_EXTENDEDKEY for the E0 prefix.
        flags = 8 | int(scan >> 8 == 0xe0)
        self.send(target, [Input(1, Payload(key=Key(0, scan & 0xff, flags | edge)))
                           for edge in (0, 2)])

    def type_text(self, target, text):
        # KEYEVENTF_UNICODE passes UTF-16 code units independently of layout.
        raw = text.encode('utf-16-le')
        units = (wt.WORD * (len(raw)//2)).from_buffer_copy(raw)
        self.send(target, [Input(1, Payload(key=Key(0, unit, flags)))
                           for unit in units for flags in (4, 6)])
        print('Win32 input Unicode units', len(units), flush=True)
