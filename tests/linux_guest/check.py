"""Run as an ordinary user under the selected kernel, never on the runner."""
from pathlib import Path
import os
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

import site_data


def main():
    series, expected = Path('/expected').read_text().split()
    kernel = os.uname().release
    assert kernel.startswith(series+'.'), (kernel, series)
    assert os.getuid() == os.getgid() == 1000 and not os.getgroups()
    assert [name for _, name in socket.if_nameindex()] == ['lo']
    print('Guest kernel', kernel, 'expected Landlock', expected, 'uid', os.getuid(), 'loopback only')
    abi = int(expected) if expected.isdecimal() else 0
    with TemporaryDirectory() as folder:
        subprocess.run(['/policy', expected], cwd=folder, check=True, timeout=15)
        for name in ('settings.mmb', 'output.bin'):
            assert (Path(folder)/name).read_bytes() == b'sample'
        assert not (Path(folder)/'other.bin').exists()
    for script in ('command', 'documents'):
        subprocess.run([sys.executable, '-S', '/tests/'+script+'.py', '/mmb'], check=True, timeout=95)

    with site_data.site() as first, site_data.site() as other:
        port = str(first.server_port)
        base = 'http://127.0.0.1:'

        def visit(stage, *flags, failure=None, target=first):
            before = list(first.visits), list(other.visits)
            url = base+str(target.server_port)+'/'+stage
            result = subprocess.run(['/mmb', '-d', '--title', '--timeout', '15', *flags, url],
                                    capture_output=True, text=True, timeout=22)
            log = result.stderr
            print('Guest CLI', stage, flags, 'exit', result.returncode, 'title', result.stdout.strip())
            if failure:
                assert result.returncode == 2 and not result.stdout and failure in log, result
                assert (first.visits, other.visits) == before
                if 'requires Landlock' in failure:
                    assert 'Loading page' not in log
                return
            label = 'write' if stage == 'seed' else stage
            assert result.returncode == 0 and result.stdout == 'Storage-'+label+'\n', result
            assert first.visits == before[0]+[label] and other.visits == before[1]
            assert ('Warning: Landlock ABI 3 unavailable' in log) == (abi < 3), result
            assert (f'Page file restrictions enabled, Landlock ABI {abi}' in log) == (abi >= 3), result
            assert ('Page TCP bind restricted' in log) == (abi >= 4), result
            assert ('signals and abstract Unix socket connections scoped' in log) == (abi >= 6), result
            assert ('Page network sockets restricted to TCP' in log) == ('--tcp-only' in flags), result

        visit('write')
        visit('read', '--tcp-only', '--allow-ip', '127.0.0.1')
        visit('read', '--require-landlock',
              failure='Page requires Landlock ABI 3 or newer' if abi < 3 else None)
        visit('read', '--allow-tcp-port', port,
              failure='--allow-tcp-port requires Landlock ABI 4 or newer' if abi < 4 else None)
        if abi >= 4:
            visit('empty', '--allow-tcp-port', port, target=other, failure='Network error')
        visit('read', '--allow-ip', '127.0.0.2', failure='--allow-ip rejected connection attempts')
        visit('clear')
        visit('empty')
        assert not other.visits
        print('Verified compatibility warnings, strict startup, IP checks, TCP and persisted draft')
    if abi >= 3:
        site_data.linux(Path('/mmb'), 0)


if __name__ == '__main__':
    main()
