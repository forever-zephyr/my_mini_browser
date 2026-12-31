"""Install the development APK on a fresh Actions emulator."""
import re
import subprocess
import time


def prepare_profile_checks(adb):
    # adbd can restart before its "root" reply reaches the host. Confirm
    # the result on the same disposable emulator before repeating anything.
    for attempt in range(2):
        adb('wait-for-device')
        if (adb('shell', 'getprop', 'ro.kernel.qemu') != '1' or
                adb('shell', 'getprop', 'ro.debuggable') != '1'):
            raise RuntimeError('Profile checks require the debuggable Actions emulator')
        disconnected = False
        try:
            adb('root', capture_errors=True)
        except subprocess.CalledProcessError as error:
            if not re.fullmatch(r'adb: (unable to connect for root: closed|device offline)',
                                (error.stderr or '').strip()):
                raise
            disconnected = True
            print('Emulator ADB disconnected during restart, checking its effective UID', flush=True)
        adb('wait-for-device')
        uid = adb('shell', 'id', '-u')
        if uid == '0':
            print('Disposable emulator profile checks ready, attempt', attempt+1, flush=True)
            return
        if not disconnected or uid != '2000' or attempt:
            raise RuntimeError('Emulator ADB did not restart with the required UID')
        time.sleep(1)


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

    closed = subprocess.CalledProcessError(1, 'adb', stderr='adb: unable to connect for root: closed\n')
    denied = subprocess.CalledProcessError(1, 'adb', stderr='adb: unauthorized')
    restart = ['', '1', '1', closed, '']
    with patch('time.sleep'), redirect_stdout(StringIO()):
        for replies, expected in ((restart+['0'], 1), (restart+['2000']+restart+['0'], 2)):
            client = Mock(side_effect=replies)
            prepare_profile_checks(client)
            assert sum(c.args == ('root',) for c in client.call_args_list) == expected
        for replies, expected, failure in ((['', '0'], 0, RuntimeError),
                                           (['', '1', '0'], 0, RuntimeError),
                                           (['', '1', '1', denied], 1, subprocess.CalledProcessError),
                                           (['', '1', '1', '', '', '2000'], 1, RuntimeError),
                                           ((restart+['2000'])*2, 2, RuntimeError)):
            client = Mock(side_effect=replies)
            try:
                prepare_profile_checks(client)
            except failure:
                assert sum(c.args == ('root',) for c in client.call_args_list) == expected
            else:
                raise AssertionError('Unexpected emulator or ADB error accepted')
    print('Verified emulator restart, bounded retry and immediate rejection of other ADB failures')
