"""Observe website data replacements on the ordinary APK without reading stored values."""
from contextlib import contextmanager
import os
from pathlib import Path
import select
import subprocess
from threading import Thread
from time import monotonic, sleep

import preference_profile


def lifetime(ui):
    """Keep the fourth page alive while retiring and restoring other channels."""
    adb, tap, find = ui.adb, ui.tap, ui.find
    first = ui.processes()
    assert set(first) == {'host', 'page0'}
    host = first['host']

    def workers(*slots):
        deadline = monotonic()+20
        while True:
            current = ui.processes()
            assert current.get('host') == host, current
            # A page can exit before its peers have noticed EOF.
            kinds = ('PageCookies', 'PageStorage')
            files = adb('shell', f'grep -H -x -e PageCookies -e PageStorage /proc/{host}/task/*/comm 2>/dev/null',
                        check=False)
            ids = {(kind, Path(path).parent.name) for path, kind in
                   (line.rsplit(':', 1) for line in files.splitlines())}
            assert all(kind in kinds and tid.isdigit() for kind, tid in ids)
            if set(current) == {'host', *slots} and all(
                    sum(kind == name for kind, _ in ids) == len(slots) for name in kinds):
                print('Android cookie and storage workers', sorted(ids), 'for', current, flush=True)
                return ids, current
            assert monotonic() < deadline, (slots, current, ids)
            sleep(.3)

    with preference_profile.site() as server:
        adb('reverse', 'tcp:8767', f'tcp:{server.server_port}')

        def visit(step):
            ui.visit('http://127.0.0.1:8767/layout/'+step)
            find('·  Layout-'+step, 35, stop='Layout-error-')

        original, _ = workers('page0')
        ui.fill_tabs(lambda: visit('check'))
        full, pages = workers('page0', 'page1', 'page2', 'page3')
        assert original < full and first.items() <= pages.items()
        visit('preview')
        tap(find('标签页'))
        tap(find('释放内存', button=True))
        find('休眠 3 个后台标签')
        tap(find('休眠', button=True))
        kept, active = workers('page3')
        assert kept < full and kept.isdisjoint(original) and active.items() <= pages.items()
        tap(find('标签页'))
        tap(find('3  ·  已休眠 · Layout-check'))
        tap(find('重新访问', button=True))
        find('·  Layout-check', 120, stop='Layout-error-')
        resumed, restored = workers('page2', 'page3')
        assert resumed & full == kept and active.items() <= restored.items()
        assert restored['page2'] != pages['page2']
        visit('forget')
        tap(find('标签页'))
        tap(find('关闭当前页'))
        find('·  Layout-preview')
        assert workers('page3') == (kept, active)
        visit('cleared')
        expected = ['check']*3 + ['preview', 'check', 'forget', 'cleared']
        assert server.observed == [(step, True) for step in expected]
        print('Sleeping and closing pages retired their workers. The foreground session survived.', flush=True)


@contextmanager
def observe(ui, *args):
    adb = ui.adb
    writers = []
    assert os.environ['GITHUB_ACTIONS'] == 'true' and os.environ['ANDROID_SERIAL'] == 'emulator-5554'
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1' and adb('shell', 'id', '-u') == '0'
    remote = '/data/local/tmp/mmb-writer'
    adb('push', str(Path(os.environ['RUNNER_TEMP'])/'mmb-writer'), remote)
    try:
        adb('shell', 'chmod', '700', remote)
        command = ['adb', '-s', 'emulator-5554', 'shell', '-T', remote, *args]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as observer:
            # Keep draining the observer during long runs. Waiting until the
            # last rename can fill the pipe and stall delivery of later events.
            def drain():
                for line in observer.stdout:
                    writers.append(line.strip())

            reader = Thread(target=drain, daemon=True)
            try:
                assert select.select([observer.stdout], [], [], 15)[0] and observer.stdout.readline().strip() == 'ready'
                reader.start()
                yield writers
            finally:
                try:
                    if observer.poll() is None:
                        observer.stdin.write('done\n')
                    observer.stdin.close()
                    observer.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    observer.kill()
                    raise
            reader.join(timeout=10)
            assert not reader.is_alive()
            assert observer.returncode == 0
    finally:
        adb('shell', 'rm', '-f', remote)


def storage_files(ui):
    first = ui.processes()
    assert set(first) == {'host', 'page0'}
    with observe(ui, 'storage') as writers:
        ui.storage()
    print('Storage replacement PIDs (0 means unknown)', writers, 'host', first['host'], flush=True)
    assert ui.processes()['host'] == first['host']
    assert len(writers) >= 6 and set(writers) == {first['host']}
    print('Host replaced all observed localStorage files across both ports and page restarts', flush=True)


def exercise(ui):
    adb, tap, find = ui.adb, ui.tap, ui.find
    with observe(ui) as writers:
        current = ui.new_tab()
        # UIAutomator must switch tabs and type the second URL while the
        # server holds the first response. Keep the two-request barrier.
        with preference_profile.site(pair_timeout=60) as server:
            adb('reverse', 'tcp:8767', f'tcp:{server.server_port}')
            url = 'http://127.0.0.1:8767/layout/'

            def visit(step):
                ui.visit(url+step)
                find('·  Layout-'+step, 35, stop='Layout-error-')

            ui.visit(url+'left')
            deadline = monotonic()+10
            while not server.observed and monotonic() < deadline:
                sleep(.1)
            assert server.observed == [('left', True)]
            tap(find('标签页'))
            tap(find('1  ·  Mini Browser'))
            visit('right')
            tap(find('标签页'))
            tap(find('2  ·  Layout-left', 25))
            visit('check')
            visit('forget')
            tap(find('标签页'))
            tap(find('1  ·  Layout-right'))
            visit('empty')
            visit('save')
            assert ui.processes() == current
            ui.reopen()
            visit('reopen')
            assert server.observed == [(step, True) for step in
                                       ('left', 'right', 'check', 'forget', 'empty', 'save', 'reopen')]
    print('Cookie file replacement PIDs', writers, 'original processes', current, flush=True)
    assert len(writers) >= 4
    assert set(writers) == {current['host']}, 'Only the host should replace persistent cookies'
    print('Two Android pages merged preferences, respected deletion and reopened without session cookies', flush=True)
    lifetime(ui)
