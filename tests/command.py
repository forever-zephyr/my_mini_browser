"""Test the command processor and repeat applicable tests on the linked CLI."""
import fcntl
import os
from pathlib import Path
import pty
import re
import subprocess
import sys
import tempfile

app = Path(sys.argv[1]).resolve()
env = dict(os.environ, TERM="xterm-256color")
env.pop("NO_COLOR", None)
timestamp = rb"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d "


def call(*args, success=True):
    p = subprocess.run([app, *args], env=env, capture_output=True, timeout=15)
    assert (p.returncode == 0) == success, (args, p.returncode, p.stderr)
    assert b"\x1b" not in p.stderr
    assert all(re.match(timestamp, line) for line in p.stderr.splitlines()), p.stderr
    return p


def tty(*args):
    master, slave = pty.openpty()
    try:
        subprocess.run([app, *args, "--list"], env=env, stderr=slave,
                       stdout=subprocess.PIPE, check=True, timeout=10)
        return os.read(master, 4096)
    finally:
        os.close(master)
        os.close(slave)


with tempfile.TemporaryDirectory() as folder:
    env["XDG_CONFIG_HOME"] = folder
    version = call("--verison").stdout
    assert version == call("--version").stdout and re.search(rb"\d+\.\d+\.\d+", version)
    help_text = call("-h").stdout.decode()
    assert help_text == call().stdout.decode() == call("--help").stdout.decode()
    for item in ["默认示例", "完整示例", "--verison", "--version", "--timeout", "--require-landlock", "--import", "--export",
                 "--bookmark", "--list", "--open-home", "--zoom", "--title", "--pull", "--push", "-color", "--wait-ms", "--download",
                 "--site-data", "--clear-site-data", "--clear-persistent-cookies", "--cookie-scopes", "--clear-cookie-scope",
                 "--allow-tcp-port", "--tcp-only", "--allow-ip"]:
        assert item in help_text
    for flag in ["-d", "-debug", "--debug", "-v"]:
        assert b"[debug]" in call(flag, "-color", "--list").stderr
        assert b"\x1b" not in tty(flag)
    assert b"\x1b[" in tty("-color")
    env["NO_COLOR"] = "1"
    assert b"\x1b" not in tty("-color")
    assert b"[debug]" not in call("--list").stderr
    backup = Path(folder, "copy.mmb")
    call("--home", "example.org", "--bookmark", "example.org/docs", "--zoom", "115", "--export", backup)
    assert call("--list").stdout == b"https://example.org/docs\n"
    alternate = Path(folder, "elsewhere", "settings")
    call("--config", alternate, "--import", backup)
    assert alternate.read_bytes() == backup.read_bytes()
    storage = alternate.parent/'LocalStorage'
    assert call('--site-data', '--config', alternate).stdout == b'' and not storage.exists()
    assert call('--cookie-scopes', '--config', alternate).stdout == b'' and not storage.exists()
    storage.mkdir()
    origin = 'https://site_a.example'
    legacy = storage/'local_https_site_a.example_443_-42.localsto'
    legacy.write_bytes(b'key--mb-sep--\nprivate--mb-sep--\n')
    second = storage/'local_https_site_a.example_443_11.localsto'
    second.write_bytes(b'\xffMMBLS1\n' + b'\0'*8)
    partition = storage/('local_https_site_a.example_443_p'+'ab'*32+'.localsto')
    partition.write_bytes(second.read_bytes())
    malformed = [storage/('local_https_site_a.example_443_p'+suffix+'.localsto')
                 for suffix in ('a'*63, 'a'*65, 'A'*64, 'g'*64)]
    for file in malformed:
        file.write_bytes(second.read_bytes())
    invalid = storage/'local_https_site_a.example_443_23.localsto'
    invalid.write_bytes(b'unrelated')
    link = storage/'local_https_site_a.example_443_52.localsto'
    link.symlink_to(legacy)
    fake = storage/'local_http_other.example_80_24.localsto'
    fake.mkdir()
    elsewhere = Path(folder)/'other'
    elsewhere.mkdir()
    (elsewhere/'LocalStorage').symlink_to(storage, target_is_directory=True)
    def sites(*args, ok=True, path=alternate):
        return call('-d', '--config', path, *args, success=ok)
    result = sites('--site-data')
    total = sum(file.stat().st_size for file in (legacy, second, partition))
    assert result.stdout == f'{origin}\t{total}\n'.encode(), result
    assert b'private' not in result.stderr
    for args in [('--site-data', '--clear-site-data', origin), ('--clear-site-data',),
                 ('--clear-site-data', origin, '--list'), ('--zoom', '90', '--clear-site-data', origin),
                 ('--clear-site-data', origin, '--push'), ('--site-data', 'example.org'),
                 ('--clear-site-data', origin+'/page'), ('--clear-site-data', '../settings'),
                 ('--clear-site-data', 'http://site_a.example'), ('--clear-site-data', origin+':8443')]:
        sites(*args, ok=False)
    sites('--clear-site-data', origin, path=elsewhere/'profile', ok=False)
    with (storage/'.mmb-data.lock').open('ab') as guard:
        fcntl.lockf(guard, fcntl.LOCK_EX)
        assert b'busy' in sites('--clear-site-data', origin, ok=False).stderr
    assert legacy.exists() and second.exists()
    sites('--clear-site-data', origin)
    assert not legacy.exists() and not second.exists() and link.is_symlink() and fake.is_dir()
    assert not partition.exists() and all(file.is_file() for file in malformed)
    assert invalid.read_bytes() == b'unrelated' and sites('--site-data').stdout == b''
    assert alternate.read_bytes() == backup.read_bytes()
    print('Per-origin cleanup respects writer lock, formats, unrelated files, directories and links')
    clear_cookies = '--clear-persistent-cookies'
    scopes, one = '--cookie-scopes', '--clear-cookie-scope'
    for args in [(one,), (one, ''), (one, 'example.org', '--list'), (scopes, '--site-data'),
                 (scopes, 'example.org'), (scopes, scopes), (scopes, one, '.example.org'),
                 (clear_cookies, one, 'example.org'), (one, 'example.org', clear_cookies)]:
        sites(*args, ok=False)
    for other in ['--site-data', '--list', 'https://example.org', clear_cookies]:
        sites(clear_cookies, other, ok=False)
    jar = storage/'persistent.cookies'
    unrelated = storage/'sample'
    marker = b'MMBC1\n'
    jar.write_bytes(b'unrelated')
    sites(clear_cookies, ok=False)
    assert jar.read_bytes() == b'unrelated'
    jar.rename(unrelated)
    jar.symlink_to(unrelated)
    sites(clear_cookies, ok=False)
    sites(scopes, ok=False)
    sites(one, 'example.org', ok=False)
    assert jar.is_symlink() and unrelated.read_bytes() == b'unrelated'
    jar.unlink()
    jar.write_bytes(marker)
    os.link(jar, storage/'extra-link')
    sites(clear_cookies, ok=False)
    sites(scopes, ok=False)
    sites(one, 'example.org', ok=False)
    (storage/'extra-link').unlink()
    with (storage/'.mmb-cookies.lock').open('ab') as guard:
        fcntl.lockf(guard, fcntl.LOCK_EX)
        assert b'busy' in sites(clear_cookies, ok=False).stderr
        assert b'busy' in sites(scopes, ok=False).stderr
        assert b'busy' in sites(one, 'example.org', ok=False).stderr
    assert jar.read_bytes() == marker
    sites(clear_cookies, path=elsewhere/'profile', ok=False)
    assert jar.is_file()
    sites(clear_cookies)
    sites(clear_cookies)
    assert not jar.exists() and unrelated.read_bytes() == b'unrelated'
    assert invalid.read_bytes() == b'unrelated' and alternate.read_bytes() == backup.read_bytes()
    print('Persistent cookie cleanup respects profile, writer lock, marker, links and neighboring files')
    exact = b'example.org\tFALSE\t/\tFALSE\t4102444800\treader_font\tlarge\n'
    private = b'#HttpOnly_Example.ORG\tFALSE\t/read\tTRUE\t4102444800\treader_theme\tsand\n'
    domain = b'.example.org\tTRUE\t/\tTRUE\t4102444800\treader_font\tsmall\n'
    child = b'news.example.org\tFALSE\t/\tFALSE\t4102444800\treader_font\tnormal\n'
    expired = b'old.example.org\tFALSE\t/\tFALSE\t1\treader_font\ttiny\n'
    for bad in (exact, b'truncated', exact.replace(b'example.org', b'bad\x1b[0m'),
                child.replace(b'4102444800', b'0')):
        before = marker + exact + bad
        jar.write_bytes(before)
        assert sites(scopes, ok=False).stdout == b''
        sites(one, 'example.org', ok=False)
        assert jar.read_bytes() == before
    before = marker + private + domain + child + expired + exact
    jar.write_bytes(before)
    usage = sites(scopes)
    assert usage.stdout == b'.example.org\t1\nexample.org\t2\nnews.example.org\t1\n'
    assert all(token not in usage.stderr for token in [b'reader_', b'/read', b'large', b'sand'])
    for bad in ('*.example.org', 'org', 'https://example.org', '../settings', 'example.org:443', 'old.example.org'):
        sites(one, bad, ok=False)
        assert jar.read_bytes() == before
    assert sites(one, 'example.org').stdout == b''
    assert jar.read_bytes() == marker + domain + child and (jar.stat().st_mode & 0o077) == 0
    sites(one, 'example.org', ok=False)
    assert sites(scopes).stdout == b'.example.org\t1\nnews.example.org\t1\n'
    sites(one, '.example.org')
    assert jar.read_bytes() == marker + child
    sites(one, 'news.example.org')
    assert not jar.exists() and not sites(scopes).stdout and alternate.read_bytes() == backup.read_bytes()
    current = b'MMBC2\n'
    for bad in [b'X\t'+exact, b'N\t'+exact, exact, b'S', b'L\t'+exact+b'S\t'+exact]:
        jar.write_bytes(current+bad)
        sites(scopes, ok=False)
        sites(one, 'example.org', ok=False)
        assert jar.read_bytes() == current+bad
    jar.write_bytes(current+b'S\t'+exact+b'N\t'+domain+b'L\t'+child)
    assert sites(scopes).stdout == b'.example.org\t1\nexample.org\t1\nnews.example.org\t1\n'
    sites(one, 'news.example.org')
    assert jar.read_bytes() == current+b'N\t'+domain+b'S\t'+exact
    sites(clear_cookies)
    assert not jar.exists()
    print('Exact cookie scopes preserve host/domain distinctions, neighboring scopes and profile data')
    for args in [["--zoom", "99x"], ["--timeout", "0"], ["--unknown"], ["--home"], ["--pull", "--push"],
                 ["--allow-ip"], ["--allow-ip", "127.0.0.1", "--list"], ["--site-data", "--allow-ip", "::1"],
                 *[["--allow-ip", ip, "example.org"] for ip in (
                     "example.org", "*", "127.1", "127.0.0.1:80", "127.0.0.1/24", "1.2.3.4/", "0.0.0.0/33",
                     "0.0.0.0/-1", "10.0.0.0/8/9", "::1/64", "::/129", "[::1]", "fe80::1%eth0")],
                 ["--tcp-only"], ["--tcp-only", "--list"], ["--site-data", "--tcp-only"],
                 ["--allow-tcp-port"], ["--allow-tcp-port","443","--list"],
                 ["--allow-tcp-port","443","--site-data"],
                 *[["--allow-tcp-port",p,"example.org"] for p in ("0","65536","443x","-1","80,443")],
                 ["--config", alternate, "--home", "file:///"], ["javascript:alert(1)"],
                 ["--wait-ms", "-1"], ["--wait-ms", "60001"], ["--timeout", "1", "--wait-ms", "1000"],
                 ["--download","out"], ["--download","out","--title","example.org"], ["--require-landlock","--list"]]:
        call(*args, success=False)
    assert alternate.read_bytes() == backup.read_bytes()
    if "--driver" in sys.argv:
        assert call("--open-home", "--timeout", "9", "--title").stdout == b"https://example.org 115 9 1\n"
        call("--allow-tcp-port", "1", "--allow-tcp-port", "65535", "--open-home")
        call("--tcp-only", "--open-home")
        call("--allow-ip", "192.0.2.0/24", "--allow-ip", "2001:db8::/32", "--open-home")
        full = [arg for i in range(64) for arg in ("--allow-ip", f"192.0.2.{i}")]
        call(*full, "--allow-ip", "::ffff:192.0.2.1", "--open-home")
        call(*full, "--allow-ip", "192.0.2.64", "--open-home", success=False)
    print("CLI version aliases, help, timestamps, terminal colors, validation and file operations passed")
