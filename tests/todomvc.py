"""Opt-in check of Microsoft's public, client-side Playwright TodoMVC demo.

Drive the unmodified browser with native input. Only examine this demo's
synthetic tasks in a fresh Actions profile. Never export a profile or image.
"""
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep


ORIGIN = 'https://demo.playwright.dev'
URL = ORIGIN+'/todomvc/'
# The first-party name written by the Windows GUI in run 52923755157.
# Check this independently of the record's contents and of the parser.
RECORD = 'local_https_demo.playwright.dev_443_8335955.localsto'
MAGIC = b'\xffMMBLS1\n'
FIRST, SECOND, RENAMED = 'orchard', 'meadow', 'river'


def tasks(data):
    assert len(data) < 16384 and data.startswith(MAGIC)
    at = len(MAGIC)

    def field():
        nonlocal at
        units, = struct.unpack_from('<I', data, at)
        at += 4
        assert at+2*units <= len(data)
        raw = data[at:at+2*units]
        at += len(raw)
        return raw.decode('utf-16le')

    values = {}
    while at < len(data):
        name, value = field(), field()
        assert name not in values
        values[name] = value
    assert 'react-todos' in values, 'Missing the TodoMVC application data'
    rows = json.loads(values['react-todos'])
    assert isinstance(rows, list)
    assert all(isinstance(row['completed'], bool) and row['id'] for row in rows)
    assert len(set(row['id'] for row in rows)) == len(rows)
    return rows


def exercise(open_page, add, toggle, rename_second, read, close):
    # Check the application rewrote the original item under the same ID,
    # not merely that a file survived restart or a static title appeared.
    ids = []

    def check(expected):
        deadline = monotonic()+15
        while True:
            data = read()
            rows = tasks(data) if data else []
            if [(r['title'], r['completed']) for r in rows] == expected:
                break
            if monotonic() >= deadline:
                raise AssertionError(('TodoMVC state mismatch', len(rows), len(expected),
                                      [(r['completed'], len(r['title']), r['title'] == SECOND,
                                        r['title'] == RENAMED, r['title'] == RENAMED[1:]) for r in rows]))
            sleep(.4)
        current = [r['id'] for r in rows]
        assert current[:len(ids)] == ids
        ids[:] = current
        print('TodoMVC tasks verified', len(rows), 'completed', sum(r['completed'] for r in rows), flush=True)

    assert not read(), 'Expected a fresh test profile'
    open_page()
    add(FIRST)
    check([(FIRST, False)])
    close()
    open_page()
    add(SECOND)
    check([(FIRST, False), (SECOND, False)])
    toggle(0)
    check([(FIRST, True), (SECOND, False)])
    rename_second()
    check([(FIRST, True), (RENAMED, False)])
    close()
    # Force the freshly loaded app to serialize both rows again. Reading
    # just the previous file would miss a failed restore in the renderer.
    open_page()
    toggle(1)
    check([(FIRST, True), (RENAMED, True)])
    close()
    check([(FIRST, True), (RENAMED, True)])
    print('Public TodoMVC created, renamed and completed two tasks across two restarts', flush=True)


def panel(width, pixel):
    # Locate the white 550 CSS pixel editor on the gray body. Wait for CSS
    # and paint instead of sending input when only the HTML title is ready.
    center = width//2
    if width < 560:
        raise AssertionError(('Unexpected test viewport width', width))
    for y in range(70, 200, 2):
        if (min(pixel(center+200, y)) >= 253 and min(pixel(center-240, y)) >= 253
                and max(pixel(5, y)) < 253 and min(pixel(center+200, y+30)) >= 253):
            return center, y


def windows(ui, exe, folder):
    from windows_keyboard import Input, Keyboard, Mouse, Payload
    from windows_startup import running
    from contextlib import ExitStack
    ct, wt, user = ui.ct, ui.wt, ui.user
    user.ClientToScreen.argtypes = [wt.HWND, ct.POINTER(wt.POINT)]
    user.WindowFromPoint.argtypes = [wt.POINT]
    user.WindowFromPoint.restype = wt.HWND
    record = Path(folder)/'MyMiniBrowser'/'LocalStorage'/RECORD

    def read():
        return record.read_bytes() if record.exists() else None

    def open_page():
        nonlocal keyboard, control, box
        ui.app = stack.enter_context(running(exe, folder, folder))
        ui.main = ui.find(None, 'MiniBrowserHost', '新标签页')
        keyboard = Keyboard(user, ui.main)
        field = ui.find(ui.main, 'Edit', '')
        pid = ui.wait('new page process', ui.visible_page)
        container, = ui.windows(ui.main, 'Static')
        control = user.GetWindow(container, 5)
        owner = wt.DWORD()
        assert control and user.GetWindowThreadProcessId(control, ct.byref(owner)) and owner.value == pid
        ui.wait('page focus', lambda: keyboard.focus() == control)
        keyboard.press(control, 'L', ctrl=True)
        ui.wait('address focus', lambda: keyboard.focus() == field)
        keyboard.type_text(field, URL)
        ui.wait('TodoMVC address', lambda: ui.text(field) == URL)
        keyboard.press(field, 13)
        ui.wait('TodoMVC title', lambda: 'TodoMVC' in ui.text(ui.main), 55)
        assert ui.text(field).split('#')[0] == URL

        def painted():
            rect = wt.RECT()
            assert user.GetClientRect(control, ct.byref(rect))
            dc = user.GetDC(control)
            assert dc
            try:
                def rgb(x, y):
                    color = keyboard.gdi.GetPixel(dc, x, y)
                    return tuple(color >> shift & 255 for shift in (0, 8, 16))
                return panel(rect.right, rgb)
            finally:
                user.ReleaseDC(control, dc)
        box = ui.wait('painted TodoMVC input', painted)
        print('Windows TodoMVC editor', box, flush=True)

    def click(x, y, count=1):
        point = wt.POINT(x, y)
        assert user.ClientToScreen(control, ct.byref(point)) and user.SetCursorPos(point.x, point.y)
        ui.wait('renderer hit test', lambda: user.WindowFromPoint(point) == control)
        assert user.GetForegroundWindow() == ui.main
        clicks = (Input * (2*count))(*[Input(0, Payload(mouse=Mouse(flags=f))) for f in (2, 4)*count])
        assert user.SendInput(len(clicks), clicks, ct.sizeof(Input)) == len(clicks)

    def add(task):
        click(box[0], box[1]+30)
        ui.wait('editor focus', lambda: keyboard.focus() == control)
        keyboard.type_text(control, task)
        keyboard.press(control, 13)

    def rename():
        click(box[0]-175, box[1]+153, 2)
        # Wait for the inline editor's left border to replace the view.
        # The native child keeps focus throughout the React state change.
        def editing():
            dc = user.GetDC(control)
            assert dc
            try:
                return any((keyboard.gdi.GetPixel(dc, box[0]+x, box[1]+153) & 255) < 215
                           for x in range(-235, -224))
            finally:
                user.ReleaseDC(control, dc)
        ui.wait('TodoMVC inline editor', editing)
        keyboard.press(control, 'A', ctrl=True)
        keyboard.type_text(control, RENAMED)
        keyboard.press(control, 13)

    def close():
        ui.post(ui.main, ui.WM_CLOSE)
        assert ui.app.wait(timeout=15) == 0

    keyboard = control = box = None
    with ExitStack() as stack:
        exercise(open_page, add, lambda row: click(box[0]-253, box[1]+94+59*row), rename, read, close)


def android(ui, *, mode='todomvc'):
    adb, find = ui.adb, ui.find
    assert os.getenv('ANDROID_SERIAL') == 'emulator-5554'
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
    folder = '/data/user/0/'+ui.package+'/files'

    def read():
        if RECORD not in adb('shell', 'ls', '-A', folder).splitlines():
            return None
        return subprocess.check_output(['adb', '-s', 'emulator-5554', 'exec-out', 'cat', folder+'/'+RECORD],
                                       timeout=10)

    def wait_paint(label, probe):
        # Read only the current AVD frame. Never save or upload screenshots.
        end = monotonic()+25
        while monotonic() < end:
            if adb('shell', 'pidof', ui.package+':page0', check=False) != page_pid:
                raise RuntimeError('Android TodoMVC page process exited while waiting for '+label)
            raw = subprocess.check_output(['adb', '-s', 'emulator-5554', 'exec-out', 'screencap'], timeout=25)
            w, h, fmt = struct.unpack_from('<III', raw)
            header = len(raw)-w*h*4
            assert header in (12, 16) and fmt in (1, 2)

            def rgb(x, y):
                return struct.unpack_from('3B', raw, header+4*((start+round(y*scale))*w+round(x*scale)))
            result = probe(round(w/scale), rgb)
            if result:
                print('Android TodoMVC', label, result, 'scale', scale, flush=True)
                return result
            sleep(.25)
        raise AssertionError('TodoMVC did not paint '+label)

    def open_page():
        nonlocal box, start, scale, page_pid
        current = ui.processes()
        assert set(current) == {'host', 'page0'}, current
        page_pid = current['page0']
        print('Android TodoMVC opening in page PID', page_pid, flush=True)
        ui.visit(URL)
        find('TodoMVC', 75, stop='访问失败')
        assert find('android.widget.EditText').get('text').split('#')[0] == URL
        # Browser.Page renders at 1.5 pixels per dp on the Pixel 5 AVD.
        _, a, _, b = map(int, re.findall(r'\d+', find('访问', button=True).get('bounds')))
        start = b+round((b-a)/12)
        scale = max(1, (b-a)/72)
        box = wait_paint('editor', panel)

    def tap(x, y):
        adb('shell', 'input', 'tap', str(round(x*scale)), str(start+round(y*scale)))

    def add(task):
        tap(box[0], box[1]+30)
        adb('shell', 'input', 'text', task)
        adb('shell', 'input', 'keyevent', 'KEYCODE_ENTER')

    def rename():
        ui.two_taps(round((box[0]-175)*scale), start+round((box[1]+153)*scale))
        # The tap instrumentation finishes before React necessarily mounts
        # its input. Check the edit border, then the selection on the text.
        def editing(width, rgb):
            return any(rgb(box[0]+x, box[1]+153)[0] < 215 for x in range(-235, -224))

        def selected(width, rgb):
            # Only the highlight in this part of the second row is blue.
            pixels = (rgb(box[0]+x, box[1]+y) for x in range(-218, -110, 2)
                      for y in range(140, 167, 2))
            blue = sum(b-r > 25 for r, g, b in pixels)
            return blue if blue > 80 else None

        wait_paint('inline editor', editing)
        if mode=='todoburst':
            assert RENAMED == 'river'  # Fixed sequence in the AVD input driver.
            result = adb('shell', 'am', 'instrument', '-w', '-e', 'mode', 'rename',
                         ui.keyboard+'/.TestSwipe')
            assert 'INSTRUMENTATION_CODE: -1' in result, result
            print('Android TodoMVC queued Ctrl+A, five letters and Enter without paint waits', flush=True)
            return
        def ctrl(key):
            adb('shell', 'input', 'keycombination', 'KEYCODE_CTRL_LEFT', 'KEYCODE_'+key)

        ctrl('A')
        wait_paint('selected title', selected)
        adb('shell', 'input', 'text', RENAMED)
        if mode=='todoclip':
            # Exercise the actual React editor, with no page instrumentation.
            # A successful paste must restore the title from the OS over
            # a different selection, not merely leave the typed title intact.
            def empty(width, rgb):
                if not editing(width, rgb):
                    return False
                return all(min(rgb(box[0]+x, box[1]+y)) > 228
                           for x in range(-210, -139, 2) for y in range(141, 166, 2))

            ctrl('A')
            wait_paint('selected replacement', selected)
            ctrl('X')
            wait_paint('empty editor after cutting', empty)
            adb('shell', 'input', 'text', 'stone')
            ctrl('A')
            wait_paint('selected temporary text', selected)
            ctrl('V')
            print('Android TodoMVC pasted the cut title over a different selection', flush=True)
        adb('shell', 'input', 'keyevent', 'KEYCODE_ENTER')

    box = start = scale = page_pid = None
    exercise(open_page, add, lambda row: tap(box[0]-253, box[1]+94+59*row), rename, read, ui.reopen)


def linux(exe):
    with TemporaryDirectory() as folder:
        env = dict(HOME=folder, PATH='/usr/bin:/bin', LANG='C.UTF-8', MMB_FONT_DIR='/usr/share/fonts')
        root = Path(folder)

        def cli(*args):
            result = subprocess.run([exe, '--config', root/'settings.mmb', *args],
                                    env=env, cwd=folder, capture_output=True, timeout=60, check=True)
            return result.stdout.decode().strip()

        def render(route, *expected):
            body = cli('--require-landlock', '--timeout', '50', '--wait-ms', '1500', URL+route)
            lines = [line.strip().lower() for line in body.splitlines()]
            visible = [item for item in (FIRST, SECOND) if item in lines]
            print('Linux TodoMVC', route or 'empty', 'visible tasks', visible, flush=True)
            assert 'todos' in lines and 'Double-click to edit a todo' in body
            assert visible == list(expected)
            if expected:
                assert '1 item left' in ' '.join(body.split())

        assert 'TodoMVC' in cli('--require-landlock', '--timeout', '50', '--title', URL)
        render('')
        # The CLI has no input device. Seed two newly generated synthetic
        # entries in its own profile, without sharing a GUI data file.
        items = [dict(id='test-1', title=FIRST, completed=True),
                 dict(id='test-2', title=SECOND, completed=False)]
        record = root/'LocalStorage'/RECORD
        record.parent.mkdir(exist_ok=True)
        data = MAGIC
        for value in ('react-todos', json.dumps(items)):
            encoded = value.encode('utf-16le')
            data += struct.pack('<I', len(encoded)//2)+encoded
        record.write_bytes(data)
        assert cli('--site-data') == ORIGIN+'\t'+str(len(data))
        render('#/', FIRST, SECOND)
        render('#/active', SECOND)
        render('#/completed', FIRST)
        assert tasks(record.read_bytes()) == items
        cli('--clear-site-data', ORIGIN)
        assert not record.exists() and not cli('--site-data')
        render('')
        print('Linux TodoMVC verified live filters and site-specific clearing', flush=True)


if __name__ == '__main__':
    assert sys.platform == 'linux' and os.getenv('GITHUB_ACTIONS') == 'true'
    linux(Path(sys.argv[1]).resolve())
