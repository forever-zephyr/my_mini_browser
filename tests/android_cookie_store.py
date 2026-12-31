"""Two live pages write different preferences. Observe the actual APK's file replacements."""
import os
from pathlib import Path
import select
import subprocess
from time import monotonic, sleep

import preference_profile


def exercise(ui):
    adb, tap, find = ui.adb, ui.tap, ui.find
    assert os.environ['GITHUB_ACTIONS'] == 'true' and os.environ['ANDROID_SERIAL'] == 'emulator-5554'
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1' and adb('shell', 'id', '-u') == '0'
    remote = '/data/local/tmp/mmb-writer'
    adb('push', str(Path(os.environ['RUNNER_TEMP'])/'mmb-writer'), remote)
    try:
        adb('shell', 'chmod', '700', remote)
        command = ['adb', '-s', 'emulator-5554', 'shell', '-T', remote]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as observer:
            try:
                assert select.select([observer.stdout], [], [], 15)[0] and observer.stdout.readline().strip() == 'ready'
                current = ui.new_tab()
                with preference_profile.site() as server:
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
            finally:
                try:
                    output, _ = observer.communicate('done\n', timeout=10)
                except subprocess.TimeoutExpired:
                    observer.kill()
                    raise
            writers = output.splitlines()
            print('Cookie file replacement PIDs', writers, 'original processes', current, flush=True)
            assert observer.returncode == 0 and len(writers) >= 4
            assert set(writers) == {current['host']}, 'Only the host should replace persistent cookies'
            print('Two Android pages merged preferences, respected deletion and reopened without session cookies', flush=True)
    finally:
        adb('shell', 'rm', '-f', remote)
