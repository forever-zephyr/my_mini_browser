"""Cancel real provisional navigations on the disposable Android emulator."""
from pending_document import site


def exercise(ui):
    root = 'http://127.0.0.1:8767'
    with site(3) as server:
        ui.adb('reverse', 'tcp:8767', f'tcp:{server.server_port}')

        def start(path, index):
            ui.visit(root + path)
            assert server.waiting[index].wait(20), server.paths
            ui.find('正在访问…', 12, stop='页面已退出')
            assert not server.closed[index].is_set()
            return ui.find('停止加载', 8, button=True)

        def draft(click):
            ui.find('·  Draft-' + str(click-1), 20, stop='页面已退出')
            assert ui.find('android.widget.EditText').get('text') == root + '/draft'
            ui.find('刷新', button=True)
            ui.adb('shell', 'input', 'tap', *ui.screen(False))
            ui.find('·  Draft-' + str(click), 15, stop='Draft-lost')

        def touch(point, action):
            ui.adb('shell', 'input', 'motionevent', action, *map(str, point))

        initial = ui.processes()
        ui.visit(root + '/draft')
        draft(1)
        point = ui.center(start('/pending', 0))
        touch(point, 'DOWN')
        touch(point, 'UP')
        assert server.closed[0].wait(10), server.paths
        draft(2)
        assert ui.processes() == initial and server.paths == ['/draft', '/pending']
        print('Stop released the provisional connection and preserved the draft', flush=True)

        # Boot both services before holding two sockets. On a busy AVD a
        # cold engine can take most of the network's 60 second timeout.
        pair = ui.new_tab()
        # UIAutomator can expose the hint as the text of an empty field.
        # Compare with this very tab before any address was entered.
        blank = ui.find('android.widget.EditText').get('text')
        assert blank in ('', '输入网址'), blank
        ui.tap(ui.find('标签页'))
        ui.tap(ui.find('1  ·  Draft-2'))
        ui.find('·  Draft-2')
        start('/redirect', 1)
        ui.tap(ui.find('标签页'))
        ui.tap(ui.find('2  ·  Mini Browser'))
        ui.find('·  Mini Browser')
        start('/pending', 2)
        ui.adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
        assert server.closed[2].wait(10), server.paths
        ui.find('·  Mini Browser', 20, stop='页面已退出')
        restored = ui.find('android.widget.EditText').get('text')
        print('New tab before and after Stop', repr(blank), repr(restored), flush=True)
        assert restored == blank, restored
        assert ui.processes() == pair and not server.closed[1].is_set()
        ui.tap(ui.find('标签页'))
        ui.tap(ui.find('1  ·  '))
        stop = ui.find('停止加载', 10, button=True)
        assert not server.closed[1].is_set()
        ui.tap(stop)
        assert server.closed[1].wait(10), server.paths
        draft(3)
        ui.visit(root + '/pending')
        ui.find('·  Resumed-3', 30, stop='页面已退出')
        ui.tap(ui.find('刷新', button=True))
        ui.find('·  Resumed-4', 20)
        assert ui.processes() == pair
        assert server.paths == ['/draft', '/pending', '/redirect'] + ['/pending']*4, server.paths
        print('Three socket closes, independent tabs, Back, retry and refresh verified', server.paths, flush=True)

        # Let the server finish between down and up. Releasing the
        # former Stop button must not reload the newly committed page.
        ui.visit(root + '/finish')
        assert server.finishing.wait(10)
        point = ui.center(ui.find('停止加载', 12, button=True))
        touch(point, 'DOWN')
        try:
            server.respond.set()
            ui.find('·  Finish-1', 20, stop='页面已退出')
            assert ui.center(ui.find('刷新', button=True)) == point
        finally:
            touch(point, 'UP')
        ui.find('·  Finish-1', 10, stop='·  Finish-2')
        assert server.paths.count('/finish') == 1, server.paths
        touch(point, 'DOWN')
        touch(point, 'UP')
        ui.find('·  Finish-2', 20)
        assert server.paths.count('/finish') == 2 and ui.processes() == pair
        print('Held Stop did not reload the committed page, fresh Refresh ran once', flush=True)
