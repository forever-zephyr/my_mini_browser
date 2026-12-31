"""Cancel real provisional navigations on the disposable Android emulator."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        state = self.server
        if self.path == '/favicon.ico':
            return self.send_error(404)
        state.paths.append(self.path)
        if self.path == '/draft':
            body = b'''<!doctype html><title>Draft-0</title>
              <style>html{background:#df4422}</style><input id="draft">
              <script>
              const field = document.querySelector('input');
              let clicks = 0;
              document.onclick = () => {
                if (field.value !== 'x'.repeat(clicks)) {document.title = 'Draft-lost'; return;}
                field.value += 'x';
                document.title = 'Draft-' + (++clicks);
              };
              </script>'''
        elif self.path == '/redirect':
            self.send_response(302)
            self.send_header('Location', '/pending')
            self.end_headers()
            return
        elif self.path == '/finish':
            number = state.paths.count('/finish')
            if number == 1:
                state.finishing.set()
                if not state.respond.wait(45):
                    return
            body = f'<!doctype html><title>Finish-{number}</title>'.encode()
        elif self.path == '/pending':
            index = state.paths.count('/pending') - 1
            if index < len(state.waiting):
                # No response headers or server close before Stop. Require
                # the peer to release the actual connection on its own.
                self.connection.settimeout(60)
                state.waiting[index].set()
                try:
                    if self.connection.recv(1):
                        return
                except ConnectionResetError:
                    pass
                except TimeoutError:
                    return
                state.closed[index].set()
                return
            body = f'<!doctype html><title>Resumed-{index}</title>'.encode()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def exercise(ui):
    root = 'http://127.0.0.1:8767'
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        server.paths = []
        server.waiting = [Event() for _ in range(3)]
        server.closed = [Event() for _ in server.waiting]
        server.finishing, server.respond = Event(), Event()
        Thread(target=server.serve_forever, daemon=True).start()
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

        try:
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
        finally:
            server.respond.set()
            print('Stop navigation paths', server.paths, 'closed', [e.is_set() for e in server.closed], flush=True)
            server.shutdown()
