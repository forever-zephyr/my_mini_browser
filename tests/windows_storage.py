"""Observe the two participating windows without driving the page event loop."""
from time import monotonic, sleep
import subprocess


def sample(pids, completed, start):
    # Only request counters for our own two browser hosts and their visible pages.
    command = ('Get-Process -Id ' + ','.join(map(str, pids)) + ' -ErrorAction Stop | '
               'ForEach-Object { "$($_.Id) $($_.PrivateMemorySize64) $($_.HandleCount)" }')
    output = subprocess.check_output(['pwsh', '-NoProfile', '-NonInteractive', '-Command', command],
                                     text=True, timeout=15)
    values = {}
    for line in output.splitlines():
        pid, private, handles = map(int, line.split())
        values[pid] = private // 1024, handles
    assert set(values) == set(pids) and len(values) == 4
    print('Storage sample', completed, 'seconds', round(monotonic()-start, 1),
          'private KiB and handles (host A, page A, host B, page B)',
          [values[pid] for pid in pids], flush=True)


def observe(hosts, turns, text, check_host):
    pids = [pid for process, _, _, renderer in hosts for pid in (process.pid, renderer)]
    start = last = monotonic()
    progress = mark = 0
    sample(pids, 0, start)
    while True:
        checkpoints = []
        for host, side in zip(hosts, 'ab'):
            check_host(host)
            process, hwnd, field, _ = host
            assert process.poll() is None and text(field).endswith('/turn-'+side)
            title = text(hwnd)
            suffix = 'Storage-turn-'+side
            if title.endswith(suffix+'-done'):
                checkpoints.append(turns)
            elif suffix+'-at-' in title:
                checkpoints.append(int(title.split('-at-')[-1]) + int(side == 'a'))
            else:
                assert title.endswith(suffix), ascii(title)
                checkpoints.append(0)
        done = min(checkpoints)
        assert progress <= done <= turns, (progress, checkpoints)
        if done > progress:
            progress, last = done, monotonic()
        if done >= mark + 512 or done == turns:
            sample(pids, done, start)
            mark = done
        if done == turns:
            return
        if monotonic() - last > 75 or monotonic() - start > 1050:
            raise TimeoutError(('No paired storage progress', checkpoints))
        sleep(.4)
