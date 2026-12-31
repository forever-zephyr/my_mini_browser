"""Use the ordinary APK with real, sometimes stalled, DocumentsProvider pipes."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from upload_reads import scenario


def exercise(ui):
    adb, find, tap = ui.adb, ui.find, ui.tap
    expected = ui.processes()
    assert set(expected) == {'host', 'page0'}

    def logs():
        return adb('logcat', '-d', 'MMBDocuments:I', 'MiniBrowser:I', '*:S')

    def wait_for(marker, number=1):
        end = monotonic()+7
        while monotonic() < end:
            if logs().count(marker) >= number:
                return
            sleep(.25)
        raise AssertionError((marker, number))

    def title(text, timeout=35):
        find('·  Read-'+text, timeout, stop='Read-error')
        assert ui.processes() == expected
        print('Documents page', text, flush=True)

    def released(name, number=1):
        wait_for('Grant active '+name, number)
        wait_for('Grant released '+name, number)
        assert logs().count('Grant active '+name) == logs().count('Grant released '+name) == number
        ui.document_grants('finished '+name)
        assert ui.processes() == expected
        print('Temporary document grant released', name, number, flush=True)

    def choose(name):
        adb('shell', 'input', 'tap', *ui.screen(False))
        find('选择文件上传', 20)
        assert find(site).get('text').startswith(site+'\n')
        tap(find('选择文件', button=True))
        # The fresh AVD shows this provider as a shortcut under "Browse
        # files in other apps". Opening the drawer on top of that shortcut
        # would leave two matching labels in the accessibility hierarchy.
        if name == 'slow':
            find('Recent files', 15, picker=True)
            tap(find('MMB Test Files', 15, picker=True))
        label = name+'.bin'
        try:
            document = find(label, 5, picker=True)
        except RuntimeError:
            # DocumentsUI shows only six of the seven fixtures on the
            # Pixel 5 AVD. Check the folder before scrolling, including
            # when the next launch remembers the previous scroll position.
            find('Files from MMB Test Files', 10, picker=True)
            x, y = map(int, ui.screen(False, painted=False))
            start, end = 3*y//2, 3*y//4
            if name in ('blocked', 'broken', 'opening'):
                start, end = end, start
            adb('shell', 'input', 'swipe', str(x), str(start), str(x), str(end), '450')
            document = find(label, 12, picker=True)
            print('Scrolled test document folder for', label, flush=True)
        assert document.get('text') == label
        print('DocumentsUI selected', name, flush=True)
        tap(document)

    def blocked():
        nonlocal pipes
        pipes += 1
        choose('blocked')
        find('取消读取', 12, button=True)
        wait_for('Pipe waiting', pipes)
        ui.document_grants('waiting for pipe', reading=True)
        assert logs().count('Reader closed after') == pipes-1

    def closed(timed_out=False):
        wait_for('Reader closed after', pipes)
        elapsed = [int(ms) for ms in re.findall(r'Reader closed after (\d+) ms', logs())]
        assert len(elapsed) == pipes
        print('Pipe closed after', elapsed[-1], 'ms, timeout', timed_out, flush=True)
        if timed_out:
            assert 28000 <= elapsed[-1] < 35000 and logs().count('Document read timed out') == 1
        else:
            assert elapsed[-1] < 28000
        released('blocked', pipes)

    pipes = 0
    with TemporaryDirectory() as temp, scenario(Path(temp), reverse=adb) as (site, seen):
        ui.visit(site+'/start')
        title('ready')
        choose('slow')
        title('sent-slow.bin', 60)
        assert seen == ['/slow.bin']
        released('slow')

        # The original File object must be preserved on every cancellation
        # and on both explicit and silent truncation of a provider stream.
        for i, name in enumerate(('short', 'broken'), 1):
            choose(name)
            title('cancel-'+str(i))
            wait_for('Finished '+name)
            released(name)
        choose('opening')
        wait_for('Waiting in open')
        tap(find('取消读取', 10, button=True))
        title('cancel-3')
        wait_for('Cancelled in open')
        released('opening')

        blocked()
        # Website data is serviced by the same file executor as WebDAV
        # and profile saves. Verify it responds while the pipe stays open.
        tap(find('菜单'))
        tap(find('网站数据', button=True))
        find('网站数据 · 本机存储', 8)
        tap(find('关闭', button=True))
        tap(find('取消读取', 6, button=True))
        title('cancel-4')
        closed()

        blocked()
        adb('shell', 'wm', 'user-rotation', 'lock', '1')
        ui.screen(True)
        find('取消读取', 10, button=True)
        adb('shell', 'wm', 'user-rotation', 'lock', '0')
        ui.screen(False)
        find('取消读取', 10, button=True)
        title('cancel-5', 40)
        closed(timed_out=True)

        blocked()
        expected = ui.new_tab()
        closed()
        tap(find('标签页'))
        tap(find('1  ·  Read-cancel-6'))
        title('cancel-6')
        blocked()
        adb('shell', 'input', 'keyevent', 'KEYCODE_HOME')
        closed()
        ui.start()
        title('cancel-7')

        blocked()
        ui.visit(site+'/fresh')
        title('ready')
        closed()
        assert find('android.widget.EditText').get('text') == site+'/fresh'
        assert seen == ['/slow.bin'], seen
        choose('retry')
        title('sent-retry.bin')
        assert seen == ['/slow.bin', '/retry.bin'], seen
        released('retry')
        events = logs()
        assert events.count('Received read-only upload buffer') == 2
        assert events.count('Grant active ') == events.count('Grant released ') == 10
        assert 'Writer failed' not in events and 'Reader failed' not in events
        print('Verified provider errors, open cancellation, settings access, rotation, timeout, '
              'tab change, background, navigation and retry on the ordinary APK', flush=True)
