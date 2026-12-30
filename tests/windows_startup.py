"""Check concurrent startup against a private Windows Actions fixture."""
from contextlib import contextmanager, ExitStack
import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
import subprocess
from time import monotonic, sleep


@contextmanager
def running(executable, folder, profile, *args):
    process = subprocess.Popen([executable, *args], cwd=folder,
                               env=dict(os.environ, LOCALAPPDATA=str(profile)))
    try:
        yield process
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)


@contextmanager
def hold_directory(root):
    # Match the host's MAXIMUM_ALLOWED handle with read/write sharing only.
    api = ct.WinDLL('kernel32', use_last_error=True)
    api.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID,
                                wt.DWORD, wt.DWORD, wt.HANDLE]
    api.CreateFileW.restype = wt.HANDLE
    api.CloseHandle.argtypes = [wt.HANDLE]
    handle = api.CreateFileW(str(root), 0x02000000, 3, None, 3, 0x02200000, None)
    if handle == ct.c_void_p(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        yield
    finally:
        api.CloseHandle(handle)


def check_startup(executable, temp):
    # Keep startup logs separate while the two processes share a profile.
    paths = [Path(temp)/name for name in ('first', 'second')]
    for folder in paths:
        folder.mkdir()
    for attempt in range(2):
        with ExitStack() as checks:
            probes = [checks.enter_context(running(executable, path, temp, '--check')) for path in paths]
            try:
                codes = [probe.wait(timeout=40) for probe in probes]
            finally:
                for path, probe in zip(paths, probes):
                    log = path/'gui-check.log'
                    code = probe.poll()
                    print('Win32 parallel startup', attempt, probe.pid, code, flush=True)
                    if code != 0:
                        report = log.read_text(errors='replace') if log.exists() else 'No startup log'
                        print('Win32 parallel startup log', ascii(report[-1200:]), flush=True)
            assert codes == [0, 0]

    # Force overlapping opens even if the scheduler serialized both launches.
    root = Path(temp)/'MyMiniBrowser'/'LocalStorage'
    log = Path(temp)/'gui-check.log'
    with hold_directory(root):
        start = monotonic()
        with running(executable, temp, temp, '--check') as probe:
            assert probe.wait(timeout=15) == 16
        report = log.read_bytes()
        assert monotonic()-start >= 1.9 and b'Website directory sharing conflict timed out' in report
        assert b'Started renderer' not in report
        print('Win32 sustained sharing conflict rejected before page startup', flush=True)
    log.unlink()
    with ExitStack() as checks:
        with hold_directory(root):
            probe = checks.enter_context(running(executable, temp, temp, '--check'))
            deadline = monotonic()+10
            while not log.exists():
                assert probe.poll() is None and monotonic() < deadline
                sleep(.02)
            sleep(.25)
            assert probe.poll() is None and b'Started renderer' not in log.read_bytes()
        assert probe.wait(timeout=40) == 0
        assert b'Started renderer' in log.read_bytes()
        print('Win32 resumed after short sharing conflict', flush=True)
