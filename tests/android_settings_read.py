"""Read profiles and one-use CAs from a separate, unreliable DocumentsProvider."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import monotonic, sleep


def exercise(ui):
    adb, find, tap = ui.adb, ui.find, ui.tap
    original = ui.processes()
    assert set(original) == {'host', 'page0'}

    def logs():
        return adb('logcat', '-d', 'MMBDocuments:I', 'MiniBrowser:I', '*:S')

    def wait(marker, count=1, timeout=8):
        end = monotonic()+timeout
        while monotonic() < end:
            if logs().count(marker) >= count:
                return
            sleep(.25)
        raise AssertionError(('Missing provider response', marker, count))

    def released(name, count):
        wait('Grant released '+name, count)
        events = logs()
        assert events.count('Grant active '+name) == events.count('Grant released '+name) == count
        ui.document_grants('settings '+name)
        assert ui.processes() == original
        print('Released settings document', name, count, flush=True)

    def zoom():
        tap(find('菜单', 14))
        value = find('缩放 · ', 10).get('text')
        adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
        return value

    def choose(name, *, certificate=False):
        tap(find('菜单', 15))
        if certificate:
            tap(find('推送到 WebDAV'))
            tap(find('选择 CA 证书', button=True))
        else:
            tap(find('从文件导入配置'))
            tap(find('继续', button=True))
        try:
            document = find(name, 5, picker=True)
        except RuntimeError:
            if name == 'restore.mmb':
                tap(find('Show roots', 10, picker=True))
                tap(find('Downloads', 10, picker=True))
            else:
                tap(find('MMB Test Files', 12, picker=True))
            document = find(name, 16, picker=True)
        tap(document)
        print('Selected', name, 'as', 'CA' if certificate else 'profile', flush=True)

    def closed(number, *, timed=False):
        wait('Reader closed after', number, 38 if timed else 8)
        times = [int(x) for x in re.findall(r'Reader closed after (\d+) ms', logs())]
        assert len(times) == number
        if timed:
            assert 28000 <= times[-1] < 35000, times
        else:
            assert times[-1] < 28000, times
        released('blocked', number)
        print('Closed settings pipe after', times[-1], 'ms, timeout', timed, flush=True)

    assert zoom() == '缩放 · 100%'
    choose('short')
    released('short', 1)
    after_short = zoom()
    print('Zoom after truncated profile with a valid prefix', after_short, flush=True)
    choose('blocked', certificate=True)
    wait('Pipe waiting')
    find('正在读取证书', 12)
    ui.document_grants('waiting for CA', reading=True)
    tap(find('取消', button=True))
    closed(1)
    assert after_short == '缩放 · 100%', after_short
    tap(find('菜单'))
    tap(find('网站数据', button=True))
    find('网站数据 · 本机存储', 8)
    tap(find('关闭', button=True))

    choose('opening', certificate=True)
    wait('Waiting in open')
    tap(find('取消读取', button=True, timeout=10))
    wait('Cancelled in open')
    released('opening', 1)
    find('使用系统证书', 10)
    find('选择 CA 证书', 10, button=True)
    find('同步', 10, button=True)
    tap(find('取消', button=True))

    choose('opening')
    wait('Waiting in open', 2)
    tap(find('取消读取', button=True, timeout=10))
    wait('Cancelled in open', 2)
    released('opening', 2)
    choose('broken')
    released('broken', 1)
    assert zoom() == '缩放 · 100%'

    # The provider deliberately answers the old Activity only after the
    # browser cancels the open and releases its temporary grant on rotation.
    choose('late')
    wait('Awaiting cancelled import')
    find('取消读取', 10, button=True)
    ui.document_grants('before rotating during import', reading=True)
    adb('shell', 'wm', 'user-rotation', 'lock', '1')
    ui.screen(True, painted=False)
    released('late', 1)
    wait('Returning profile after cancellation and grant release')
    assert 'Finished late' in logs() and 'Writer failed for late' not in logs()
    adb('shell', 'wm', 'user-rotation', 'lock', '0')
    ui.screen(False, painted=False)
    find('·  Mini Browser', 30)
    assert zoom() == '缩放 · 100%'
    print('Ignored valid late profile after rotation and grant release', flush=True)

    choose('blocked')
    wait('Pipe waiting', 2)
    find('取消读取', 10, button=True)
    ui.document_grants('waiting for profile', reading=True)
    closed(2, timed=True)
    assert zoom() == '缩放 · 100%'
    choose('blocked')
    wait('Pipe waiting', 3)
    find('取消读取', 10, button=True)
    adb('shell', 'input', 'keyevent', 'KEYCODE_HOME')
    closed(3)
    ui.start()
    find('·  Mini Browser', 30)
    assert zoom() == '缩放 · 100%'
    with TemporaryDirectory() as temp:
        profile = Path(temp)/'restore.mmb'
        profile.write_bytes(b'MMB/1\nhome=\nzoom=135\nbookmark=https://example.org/restore\n')
        location = '/sdcard/Download/restore.mmb'
        adb('push', str(profile), location)
        adb('shell', 'am', 'broadcast', '-a', 'android.intent.action.MEDIA_SCANNER_SCAN_FILE',
            '-d', 'file://'+location)
    choose('restore.mmb')
    assert zoom() == '缩放 · 135%'
    ui.document_grants('import after cancelled reads')
    adb('shell', 'am', 'force-stop', ui.package)
    ui.start()
    find('·  Mini Browser', 100)
    tap(find('菜单'))
    find('缩放 · 135%')
    tap(find('打开或删除书签'))
    find('https://example.org/restore')
    print('Verified interrupted settings reads, grant release, retry and restart', flush=True)
