"""Save through real system grants and reliable pipes on the disposable emulator."""
import re
from time import monotonic, sleep


def exercise(ui):
    adb, find, tap = ui.adb, ui.find, ui.tap
    initial = ui.processes()
    assert set(initial) == {'host', 'page0'}

    def logs():
        return adb('logcat', '-d', 'MMBDocuments:I', '*:S')

    def wait(marker, timeout=10):
        end = monotonic()+timeout
        while monotonic() < end:
            events = logs()
            assert 'Sink failed' not in events and 'Grant retained' not in events
            if marker in events:
                return
            sleep(.25)
        raise AssertionError(('Missing document writer event', marker))

    def save(number):
        if number in (1, 5, 7, 8):
            tap(find('菜单', 15))
            tap(find('导出配置到文件'))
            label = 'profile.mmb'
        else:
            ui.visit('http://127.0.0.1:8765/attachment-max')
            find('16777216 字节', 45)
            tap(find('选择保存位置', button=True))
            label = 'download.bin'
        find(label, 20, picker=True)
        try:
            find('Files from MMB Test Files', 4, picker=True)
        except RuntimeError:
            tap(find('Show roots', 8, picker=True))
            tap(find('MMB Test Files', 12, picker=True))
            find('Files from MMB Test Files', 10, picker=True)
        tap(find('Save', 15, picker=True))
        wait('Grant active out'+str(number), 30)
        print('Opened write sink', number, flush=True)

    def released(number, message=None):
        name = 'out'+str(number)
        wait('Grant released '+name)
        ui.document_grants('finished '+name)
        assert ui.processes() == initial
        events = logs()
        assert events.count('Created out') == number
        assert events.count('Grant active '+name) == events.count('Grant released '+name) == 1
        if message:
            find(message, 10)
            tap(find('关闭保存提示', 10, button=True))
        print('Write grant released', name, message or 'delivered', flush=True)

    save(1)
    wait('Waiting for write open cancellation')
    ui.document_grants('opening export', writing=True)
    tap(find('菜单', 10))
    tap(find('网站数据', button=True))
    find('网站数据 · 本机存储', 8)
    tap(find('关闭', button=True))
    assert 'Grant released out1' not in logs()
    print('Website data available during blocked export', flush=True)
    tap(find('取消保存', 8, button=True))
    wait('Write open cancelled')
    released(1, '已取消保存')
    tap(find('菜单'))
    tap(find('缩放 · 100%'))
    tap(find('125'))
    tap(find('菜单'))
    find('缩放 · 125%')
    adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')

    for number in (2, 3):
        save(number)
        wait('Sink stalled out'+str(number))
        ui.document_grants('stalled attachment', writing=True)
        find('取消保存', 10, button=True)
        if number == 2:
            adb('shell', 'wm', 'user-rotation', 'lock', '1')
            ui.screen(True, painted=False)
            tap(find('取消保存', 10, button=True))
        marker = f'Writer aborted out{number} after '
        wait(marker, 38 if number == 3 else 8)
        elapsed = int(re.search(marker+r'(\d+) ms', logs())[1])
        print('Writer stopped after', elapsed, 'ms', flush=True)
        if number == 2:
            assert elapsed < 28000
            released(number, '已取消保存')
            adb('shell', 'wm', 'user-rotation', 'lock', '0')
            ui.screen(False, painted=False)
        else:
            assert 27000 <= elapsed < 35000
            released(number, '保存超时')

    save(4)
    wait('Provider rejected prefix out4')
    released(4, '附件保存失败')
    save(5)
    wait('Verified sink out5 bytes '+str(len(b'MMB/1\nhome=\nzoom=125\n')))
    released(5)
    save(6)
    wait('Verified sink out6 bytes 16777216', 35)
    released(6)

    # The provider keeps openFile running despite cancellation. A second
    # export must not start DocumentsUI, queue a snapshot or take a grant.
    save(7)
    wait('Waiting for overlapping import')
    tap(find('取消保存', 8, button=True))
    released(7, '已取消保存')
    tap(find('菜单'))
    tap(find('导出配置到文件'))
    tap(find('菜单', 10))
    find('缩放 · 125%')
    tap(find('从文件导入配置'))
    tap(find('继续', button=True))
    try:
        document = find('broken.bin', 5, picker=True)
    except RuntimeError:
        tap(find('MMB Test Files', 12, picker=True))
        document = find('broken.bin', 16, picker=True)
    tap(document)
    wait('Late writer closed without data', 15)
    wait('Grant released broken')
    events = logs()
    assert events.index('Grant released out7') < events.index('Grant active broken') < events.index(
        'Returning late writer after cancellation') < events.index('Late writer closed without data')
    assert events.count('Created out') == 7
    ui.document_grants('late writer and overlapping import')
    print('Late writer received zero bytes, duplicate export refused and import completed', flush=True)
    save(8)
    wait('Verified sink out8 bytes '+str(len(b'MMB/1\nhome=\nzoom=125\n')))
    released(8)
    ui.visit('http://127.0.0.1:8765/page')
    find('Android-42')
    assert ui.processes() == initial
    print('Verified cancellation, timeout, provider error and both retries on original APK', flush=True)
