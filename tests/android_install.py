"""Install the development APK on a fresh Actions emulator."""
import re
import subprocess
import time


def install_development(adb):
    for delay in (3, 6, None):
        try:
            result = adb('install', '--no-streaming', 'MiniBrowser-dev.apk', capture_errors=True)
        except subprocess.CalledProcessError as error:
            diagnostic = (error.stdout or '') + '\n' + (error.stderr or '')
            # The pm wrapper could not start its command. Never retry a
            # rejected APK, an interrupted transfer or a failed upgrade.
            if (delay is None or 'Failure [' in diagnostic or
                    not re.search(r"^/system/bin/pm\[\d+\]: can't fork - try again$", diagnostic, re.M)):
                print(diagnostic.strip(), flush=True)
                raise
            print(f'Emulator package manager could not fork, retrying in {delay}s', flush=True)
            time.sleep(delay)
        else:
            assert 'Success' in result.splitlines(), result
            return


if __name__ == '__main__':
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import Mock, patch

    busy = subprocess.CalledProcessError(1, 'adb', stderr="/system/bin/pm[2]: can't fork - try again\n")
    rejected = subprocess.CalledProcessError(1, 'adb', output='Failure [INSTALL_FAILED_INVALID_APK]')
    with patch('time.sleep') as pause, redirect_stdout(StringIO()):
        # Exercise both the reported failure and termination conditions.
        client = Mock(side_effect=[busy, 'Performing Push Install\nSuccess'])
        install_development(client)
        assert client.call_count == 2
        pause.assert_called_once_with(3)
        for error, count in ((busy, 3), (rejected, 1)):
            client = Mock(side_effect=error)
            try:
                install_development(client)
            except subprocess.CalledProcessError as actual:
                assert actual is error and client.call_count == count
            else:
                raise AssertionError('Installation failure was ignored')
    print('Verified bounded package manager retries and immediate APK rejection')
