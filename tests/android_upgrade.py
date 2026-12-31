"""Install two source-built versions over one profile on the disposable API 34 AVD."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ci'))
from upgrade.apk import selected_build

before_code = selected_build('before')[0]
after_code = selected_build('after')[0]
site = 'http://127.0.0.1:8767'
index = 'http://localhost:8767'
old = ['reader_color=amber']
tab = old + ['reader_temporary=yes']
new = old + ['reader_size=large']
private = ['reader_layout=compact']
# MMBC1 discarded SameSite, so only the preference written after migration
# can cross sites. MMBC2 preserves the original Lax preference as well.
cross_site = ['reader_size=large'] if os.environ.get('UPGRADE_FROM') == 'legacy' else new
draft = '第一稿 📖\n第 7 页'
edited = draft + '，已校对'
# Request order also distinguishes a new launch from a stale title in a surviving Activity.
plan = [
    ('write', site+'/story', [], tab),
    ('setup', site+'/home', tab + private, tab),
    ('intact', site+'/home', old + private, old),
    ('migrated', site+'/home', old + private, old),
    ('edit', site+'/story', old + private, new),
    ('index', index+'/list', [], []),
    ('return', site+'/return', cross_site, new),
    ('restart', site+'/home', new + private, new),
]


class Reader(BaseHTTPRequestHandler):
    def do_GET(self):
        url = 'http://' + self.headers['Host'] + self.path
        if url not in {entry[1] for entry in plan}:
            return self.send_error(404)
        seen = self.server.seen
        if len(seen) >= len(plan):
            seen.append(('extra', False))
            return self.send_error(409)
        label, route, expected, visible = plan[len(seen)]
        rows = sorted(pair.strip() for header in self.headers.get_all('Cookie', [])
                      for pair in header.split(';') if pair.strip().startswith('reader_'))
        valid = url == route and rows == sorted(expected)
        seen.append((label, valid))
        print('Upgrade request', label, url, 'matches', valid, 'preferences', len(rows), flush=True)
        initial = None if label in ('write', 'index') else edited if label in ('return', 'restart') else draft
        script = ''
        if label == 'write':
            script = f"""localStorage.setItem('草稿', {json.dumps(draft)});
                         sessionStorage.setItem('preview', 'open');
                         document.cookie='reader_temporary=yes; Path=/';"""
        elif label == 'edit':
            script = f"""localStorage.setItem('草稿', {json.dumps(edited)});
                         document.cookie='reader_size=large; SameSite=Lax; Path=/; Max-Age=3600';"""
        next_page = f"document.getElementById('link').click()" if label == 'index' else f"document.title='Upgrade-{label}'"
        body = f"""<!doctype html><meta charset="utf-8"><a id="link" href="{site}/return">read</a><script>
          document.title = 'Upgrade-error-{label}';
          const correct = {json.dumps(valid)} && localStorage.getItem('草稿') === {json.dumps(initial)}
            && sessionStorage.getItem('preview') === {json.dumps('open' if label == 'setup' else None)};
          if (correct) {{
            {script}
            const values = document.cookie.split(';').map(x=>x.trim()).filter(x=>x.startsWith('reader_')).sort();
            if (JSON.stringify(values) === JSON.stringify({json.dumps(sorted(visible))})) {{ {next_page} }}
          }}
        </script>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        if label == 'write':
            self.send_header('Set-Cookie', 'reader_color=amber; SameSite=Lax; Path=/; Max-Age=3600')
            self.send_header('Set-Cookie', 'reader_layout=compact; SameSite=Strict; HttpOnly; Path=/; Max-Age=3600')
        self.end_headers()
        self.wfile.write(body)


def exercise(ui):
    adb, find, tap = ui.adb, ui.find, ui.tap
    assert os.environ['GITHUB_ACTIONS'] == 'true' and os.environ['ANDROID_SERIAL'] == 'emulator-5554'
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
    work = Path(os.environ['RUNNER_TEMP']) / 'mmb-upgrade'

    def install(name, rejection=None):
        args = ['adb', '-s', 'emulator-5554', 'install', '-r', '--no-streaming', work/name]
        result = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        if rejection:
            assert result.returncode and rejection in result.stdout, result.stdout
        else:
            assert result.returncode == 0 and 'Success' in result.stdout, result.stdout
        print('Android installation', name, rejection or 'accepted', flush=True)

    def identity(code):
        details = adb('shell', 'dumpsys', 'package', ui.package)
        assert re.search(rf'\bversionCode={code}\b', details), 'Unexpected installed version'
        uid = re.search(r'uid:(\d+)', adb('shell', 'pm', 'list', 'packages', '-U', ui.package))[1]
        since = re.search(r'firstInstallTime=([^\r\n]+)', details)[1]
        print('Installed versionCode', code, 'uid', uid, 'first install', since, flush=True)
        return uid, since

    def check(label):
        find('·  Upgrade-'+label, 100, stop='Upgrade-error-')
        position = next(i for i, entry in enumerate(plan) if entry[0] == label)
        assert find('android.widget.EditText').get('text') == plan[position][1]
        assert server.seen == [(row[0], True) for row in plan[:position+1]], server.seen

    with ThreadingHTTPServer(('127.0.0.1', 0), Reader) as server:
        server.seen = []
        Thread(target=server.serve_forever, daemon=True).start()
        adb('reverse', 'tcp:8767', f'tcp:{server.server_port}')
        install('before.apk')
        initial = identity(before_code)
        ui.start()
        find('·  Mini Browser', 100)
        ui.visit(site+'/story')
        check('write')
        tap(find('菜单'))
        tap(find('添加当前页到书签'))
        tap(find('菜单'))
        tap(find('缩放 · 100%'))
        tap(find('125'))
        ui.visit(site+'/home')
        check('setup')
        tap(find('菜单'))
        x, y = ui.center(find('缩放 · 125%'))
        top = ui.center(find('添加当前页到书签'))[1]
        adb('shell', 'input', 'swipe', str(x), str(y), str(x), str(top), '320')
        tap(find('将当前页设为主页'))
        tap(find('菜单'))
        tap(find('退出浏览器', button=True))
        tap(find('退出', button=True))
        adb('shell', 'am', 'force-stop', ui.package)

        install('after.original.apk', 'INSTALL_FAILED_UPDATE_INCOMPATIBLE')
        assert identity(before_code) == initial
        ui.start()
        check('intact')
        old_files = ['roots.pem'] if before_code <= 7 else []
        assert ui.system_root_files() == old_files
        # A previous export might also have stopped before the atomic rename.
        adb('shell', 'touch', '/data/user/0/'+ui.package+'/files/roots.tmp')
        running = ui.processes()
        assert set(running) == {'host', 'page0'}
        install('after.apk')
        assert identity(after_code) == initial
        assert ui.system_root_files() == old_files + ['roots.tmp']
        ui.start()
        check('migrated')
        assert not ui.system_root_files(), 'Upgrade left an obsolete CA file'
        assert not set(running.values()).intersection(ui.processes().values())
        tap(find('菜单'))
        find('缩放 · 125%')
        tap(find('打开或删除书签'))
        tap(find(site+'/story'))
        tap(find('访问'))
        check('edit')
        ui.visit(index+'/list')
        check('return')
        adb('shell', 'am', 'force-stop', ui.package)
        install('before.apk', 'INSTALL_FAILED_VERSION_DOWNGRADE')
        assert identity(after_code) == initial
        ui.start()
        check('restart')
        assert not ui.system_root_files(), 'Restart recreated the CA file'
        tap(find('菜单'))
        tap(find('导出配置到文件'))
        find('profile.mmb', 30, picker=True)
        tap(find('Save', 25, picker=True))
        expected = f'MMB/1\nhome={site}/home\nzoom=125\nbookmark={site}/story\n'.encode()
        ui.verify_saved_file('profile.mmb', expected)
        ui.document_grants('upgrade profile export')
        server.shutdown()
        print('Upgrade preserved profile, migrated preferences and edited draft across', len(server.seen),
              'requests, without persisting the page session', flush=True)
