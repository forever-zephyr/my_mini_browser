"""Drive the packaged Win32 toolbar, page keyboard and two independent sockets."""
import ctypes as ct
from ctypes import wintypes as wt
from pending_document import site
from windows_keyboard import GuiThread, Input, Keyboard, Mouse, Payload


def exercise(ui):
    main, user, wait, text = ui.main, ui.user, ui.wait, ui.text
    field = ui.find(main, 'Edit', '')
    first = wait('initial renderer', ui.visible_page)
    keyboard = Keyboard(user, main)
    user.ClientToScreen.argtypes = [wt.HWND, ct.POINTER(wt.POINT)]
    user.WindowFromPoint.argtypes = [wt.POINT]
    user.WindowFromPoint.restype = wt.HWND
    refresh = user.GetDlgItem(main, 102)

    def press(key, ctrl=False):
        target = wait('foreground control', keyboard.focus)
        keyboard.press(target, key, ctrl=ctrl)

    def mouse(flags):
        event = Input(0, Payload(mouse=Mouse(flags=flags)))
        assert user.GetForegroundWindow() == main
        assert user.SendInput(1, ct.byref(event), ct.sizeof(Input)) == 1

    def point_at(handle, offset=12):
        point = wt.POINT(offset, offset)
        assert user.ClientToScreen(handle, ct.byref(point)) and user.SetCursorPos(point.x, point.y)
        wait('pointer over target', lambda: user.WindowFromPoint(point) == handle)

    def capture():
        info = GuiThread(ct.sizeof(GuiThread))
        assert user.GetGUIThreadInfo(0, ct.byref(info))
        return info.capture

    def stop():
        return next((h for h in ui.windows(main, 'Button') if text(h) == '停止加载'), None)

    def page(label, path, pid):
        wait(label, lambda: label in text(main) and ui.visible_page() == pid)
        wait('restored address', lambda: text(field) == (root + path if path else ''))
        wait('refresh visible', lambda: user.IsWindowVisible(refresh) and not stop())

    def draft(n):
        page(f'Draft-{n-1}', '/draft', first)
        container, = ui.windows(main, 'Static')
        control = user.GetWindow(container, 5)
        wait('draft painted', lambda: keyboard.painted(control, 'draft', (223, 68, 34)))
        point_at(control, 120)
        mouse(2)
        mouse(4)
        wait('edited original draft', lambda: f'Draft-{n}' in text(main))
        wait('page keyboard focus', lambda: keyboard.focus() == control)

    def visit(path):
        assert ui.send(field, ui.WM_SETTEXT, 0, ct.create_unicode_buffer(root + path))
        ui.post(field, ui.WM_KEYDOWN, 13)

    def pending(i):
        assert server.waiting[i].wait(12), server.paths
        button = wait('Stop loading', stop, 8)
        assert not server.closed[i].is_set() and not user.IsWindowVisible(refresh)
        return button

    def closed(i):
        assert server.closed[i].wait(8), (server.paths, i)

    with site(4) as server:
        root = f'http://127.0.0.1:{server.server_port}'
        try:
            visit('/draft')
            draft(1)
            visit('/pending')
            button = pending(0)
            point_at(button)
            mouse(2)
            mouse(4)
            closed(0)
            draft(2)
            print('Stop closed the socket and preserved the draft and renderer', first, flush=True)

            # A link initiated inside the live document leaves focus in the web control.
            press(0x71)  # F2, handled by the test page.
            pending(1)
            assert ui.visible_page() == first and keyboard.focus() != main
            press(27)
            closed(1)
            draft(3)
            print('Esc from the web control cancelled a page navigation', flush=True)

            visit('/redirect')
            pending(2)
            ui.post(user.GetDlgItem(main, 111), ui.BM_CLICK)
            wait('new tab', lambda: '新标签页' in text(main) and ui.visible_page() not in (None, first))
            second = ui.visible_page()
            assert not stop() and not server.closed[2].is_set()
            visit('/pending')
            pending(3)
            wait('loading host focus', lambda: keyboard.focus() == main)
            press(27)
            closed(3)
            page('新标签页', '', second)
            assert not server.closed[2].is_set()
            press(9, ctrl=True)
            button = pending(2)
            ui.post(button, ui.BM_CLICK)
            closed(2)
            draft(4)
            assert server.paths == ['/draft', '/pending', '/pending', '/redirect', '/pending', '/pending']
            visit('/pending')
            page('Resumed-4', '/pending', first)
            ui.post(refresh, ui.BM_CLICK)
            page('Resumed-5', '/pending', first)
            print('Two tabs, redirect, host Esc, four closes, revisit and refresh verified', flush=True)

            visit('/finish')
            assert server.finishing.wait(10)
            button = wait('stop before finish', stop)
            point_at(button)
            mouse(2)
            try:
                wait('stop captured', lambda: capture() == button)
                server.respond.set()
                page('Finish-1', '/finish', first)
                wait('released old control', lambda: not capture())
            finally:
                mouse(4)
            # The old mouse-up is dispatched before this subsequent input.
            assert server.paths.count('/finish') == 1
            point_at(refresh)
            mouse(2)
            mouse(4)
            page('Finish-2', '/finish', first)
            assert server.paths.count('/finish') == 2
            print('Held Stop did not reload the newly committed page, fresh Refresh ran once', flush=True)
        finally:
            print('Win32 navigation state', ascii(text(main)), ascii(text(field)),
                  'visible controls', [ascii(text(h)) for h in ui.windows(main, 'Button')], flush=True)
