"""Test the unmodified APK with real low space on the single-use Actions AVD."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import re
import select
import struct
import subprocess

import storage_limits


@contextmanager
def reservation(adb):
    if (os.getenv('GITHUB_ACTIONS') != 'true' or os.getenv('ANDROID_SERIAL') != 'emulator-5554'
            or os.getenv('MMB_UI_SUITE') != 'diskfull' or adb('emu', 'avd', 'name').splitlines()[0] != 'mini'
            or adb('shell', 'getprop', 'ro.kernel.qemu') != '1' or adb('shell', 'id', '-u') != '0'):
        raise RuntimeError('Expected the dedicated mini emulator')
    remote = '/data/local/tmp/mmb-reserve'
    adb('push', str(Path(os.environ['RUNNER_TEMP'])/'mmb-reserve'), remote)
    try:
        adb('shell', 'chmod', '700', remote)
        command = ['adb', '-s', 'emulator-5554', 'shell', '-T', remote]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
            def check_space(stage):
                assert select.select([proc.stdout], [], [], 30)[0], 'No reservation response'
                ready = proc.stdout.readline().strip()
                print('Android disk space before', stage, ready, flush=True)
                assert re.fullmatch(r'remaining \d+', ready) and proc.poll() is None
                assert 1024**2 <= int(ready.split()[1]) < 6*1024**2

            def recheck():
                proc.stdin.write('c')
                proc.stdin.flush()
                check_space('manual retry')

            try:
                check_space('6 MiB replacement')
                yield recheck
            finally:
                # The anonymous file is also released on EOF, exit or alarm.
                try:
                    output, _ = proc.communicate('r', timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    raise
                print('Android disk space before and after release', output.strip(), proc.returncode, flush=True)
            assert proc.returncode == 0 and re.fullmatch(r'release \d+ \d+', output.strip())
    finally:
        adb('shell', 'rm', '-f', remote)


def record(value):
    data = b'\xffMMBLS1\n'
    for item in ('草稿', value):
        encoded = item.encode('utf-16le')
        data += struct.pack('<I', len(encoded)//2) + encoded
    return len(data), sha256(data).hexdigest()


def exercise(ui):
    adb, find, tap = ui.adb, ui.find, ui.tap
    folder = '/data/user/0/'+ui.package+'/files'
    url = 'http://127.0.0.1:8767/'

    def heading(label, warning=''):
        caption = '0.1.0-dev  ·  '+(warning+'  ·  ' if warning else '')+'Limit-'+label
        print('Android disk', find(caption, 25, stop='Limit-error-').get('text'), flush=True)

    def files():
        return set(adb('shell', 'ls', '-A', folder).splitlines())

    def verify(expected):
        assert files() == original, 'Unexpected temporary files in the test profile'
        size = int(adb('shell', 'stat', '-c', '%s', path))
        digest = adb('shell', 'sha256sum', path).split()[0]
        assert (size, digest) == expected
        print('Android verified storage bytes', size, digest, flush=True)

    def retry(before_tap=None):
        tap(find('菜单', 10))
        tap(find('退出浏览器', 10, button=True))
        find('1 个标签页有未保存的网站数据', 10)
        button = find('重试保存', 10, button=True)
        if before_tap:
            before_tap()
        tap(button)

    with storage_limits.site() as store:
        adb('reverse', 'tcp:8767', f'tcp:{store.server_port}')
        ui.visit(url+'seed')
        heading('seed')
        ui.reopen()
        original = files()
        name, = [item for item in original if item.endswith('.localsto')]
        assert re.fullmatch(r'local_http_127\.0\.0\.1_8767_-?\d+\.localsto', name)
        path = folder+'/'+name
        small, large = record('saved'), record('a'*(3*1024**2))
        verify(small)
        ui.visit(url+'disk')
        assert store.waiting.wait(20)
        heading('ready')
        processes = ui.processes()
        assert set(processes) == {'host', 'page0'}
        with reservation(adb) as recheck:
            store.resume.set()
            heading('disk', storage_limits.warning)
            verify(small)
            retry(recheck)
            heading('disk', storage_limits.warning+'，重试失败')
            verify(small)
        retry()
        heading('disk')
        assert ui.processes() == processes
        verify(large)
        ui.reopen()
        assert ui.processes()['page0'] != processes['page0']
        ui.visit(url+'read-large')
        heading('read-large')
        verify(large)
        assert store.visits == ['seed', 'disk', 'read-large']
        print('Android old file, cleanup, same-page retry and cold readback verified', flush=True)
