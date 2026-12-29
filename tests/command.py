"""Test the command processor and repeat applicable tests on the linked CLI."""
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
                 "--bookmark", "--list", "--open-home", "--zoom", "--title", "--pull", "--push", "-color", "--wait-ms", "--download"]:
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
    for args in [["--zoom", "99x"], ["--timeout", "0"], ["--unknown"], ["--home"], ["--pull", "--push"],
                 ["--config", alternate, "--home", "file:///"], ["javascript:alert(1)"],
                 ["--wait-ms", "-1"], ["--wait-ms", "60001"], ["--timeout", "1", "--wait-ms", "1000"],
                 ["--download","out"], ["--download","out","--title","example.org"], ["--require-landlock","--list"]]:
        call(*args, success=False)
    assert alternate.read_bytes() == backup.read_bytes()
    if "--driver" in sys.argv:
        assert call("--open-home", "--timeout", "9", "--title").stdout == b"https://example.org 115 9 1\n"
    print("CLI version aliases, help, timestamps, terminal colors, validation and file operations passed")
