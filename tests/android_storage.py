"""Alternate real storage events in two tabs of the unmodified development APK."""
from time import monotonic, sleep

from android_cookie_store import observe
import site_data


def exercise(ui):
    turns = 4096
    origin = 'http://127.0.0.1:8767/'
    adb, find, tap = ui.adb, ui.find, ui.tap

    def sample(count):
        assert ui.processes() == pair
        # Numeric descriptors only, no target names or contents.
        fds = {}
        for role, pid in pair.items():
            entries = adb('shell', 'ls', '-1', f'/proc/{pid}/fd').splitlines()
            assert entries and all(item.isdigit() for item in entries)
            fds[role] = len(entries)
        print('Android paired storage', count, 'seconds', round(monotonic()-start, 1),
              'open descriptors', fds, flush=True)
        ui.memory('storage-'+str(count), expected=3)

    def heading(title):
        find('0.1.0-dev  ·  Storage-'+title, 60, stop='Storage-error-')

    with site_data.site(turns=turns) as server:
        adb('reverse', 'tcp:8767', f'tcp:{server.server_port}')
        with observe(ui, 'storage') as writers:
            ui.visit(origin+'turn-a')
            heading('turn-a')
            pair = ui.new_tab()
            assert len(writers) == 1 and writers[0] == pair['host']
            start = monotonic()
            sample(0)
            ui.visit(origin+'turn-b')
            # A writes the seed 0. B starts with 1, then each page checks
            # the other page's event before advancing the same key by one.
            last = monotonic()
            progress = mark = 0
            while progress < turns:
                count = len(writers)-1
                assert progress <= count <= turns
                if count > progress:
                    progress, last = count, monotonic()
                if count >= mark+512 or count == turns:
                    sample(count)
                    mark = count
                if monotonic()-last > 75 or monotonic()-start > 1500:
                    tap(find('标签页'))
                    titles = [find(f'{i}  ·  ').get('text') for i in (1, 2)]
                    raise TimeoutError(('Storage event chain stopped', count, titles))
                sleep(.25)
            heading('turn-b-done')
            tap(find('标签页'))
            tap(find('1  ·  Storage-turn-a-done', 30, stop='Storage-error-'))
            heading('turn-a-done')
            assert ui.processes() == pair
        assert len(writers) == turns+1 and set(writers) == {pair['host']}
        print('Android checked', turns, 'alternating edits and', len(writers),
              'host replacements including the seed', flush=True)

        # A fresh process reads the completed record before any graceful exit.
        tap(find('标签页'))
        tap(find('新建标签页'))
        find('·  Mini Browser', 100)
        ui.visit(origin+'checkpoint')
        heading('checkpoint-'+str(turns))
        third = ui.processes()
        assert set(third) == {*pair, 'page2'} and pair.items() <= third.items()
        adb('shell', 'am', 'force-stop', ui.package)
        assert not ui.processes()
        ui.start()
        find('·  Mini Browser', 100)
        ui.visit(origin+'checkpoint')
        heading('checkpoint-'+str(turns))
        cold = ui.processes()
        assert set(cold) == {'host', 'page0'} and set(cold.values()).isdisjoint(third.values())
        assert server.visits == ['turn-a', 'turn-b', 'checkpoint', 'checkpoint']
        print('Third page and cold app read the last value with an empty session', flush=True)
