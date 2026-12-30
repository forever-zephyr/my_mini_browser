"""Synthetic browser fixtures owned by the runner user, separate from server keys."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import re
import subprocess
import sys


@contextmanager
def page_directory():
    with TemporaryDirectory() as root:
        if sys.platform == "win32":
            if os.environ.get("GITHUB_ACTIONS") != "true":
                raise RuntimeError("Use a disposable Windows Actions runner")
            # On an elevated runner, the owner in Python's private temporary
            # directory ACL can be Administrators. Grant just the current user
            # access to this new directory before creating its test files.
            identity = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"])
            sid, = re.findall(rb"S-1-[0-9-]+", identity)
            subprocess.run(["icacls", root, "/grant", "*"+sid.decode("ascii")+":(OI)(CI)M"],
                           check=True, stdout=subprocess.DEVNULL)
        yield root


if __name__ == "__main__":
    probe = Path(sys.argv[1]).resolve()

    def check(root):
        sample = Path(root) / "trust-test.txt"
        sample.write_bytes(b"sample")
        profile = Path(root) / 'settings.mmb'
        download = Path(root) / 'attachment.bin'
        for path in (profile, download):
            path.write_bytes(b'host')
        result = subprocess.run([probe], env=dict(os.environ, LOCALAPPDATA=root,
                                                  MMB_CA_FILE=str(sample)), timeout=45)
        assert not (Path(root)/'outside.tmp').exists()
        for path in (profile, download):
            assert path.read_bytes() == b'host'
            path.write_bytes(b'still writable by host')
        return result.returncode

    with TemporaryDirectory() as temp:
        result = check(temp)
        assert result in (0, 31), result
        print("Default private directory read:", "denied" if result == 31 else "allowed", flush=True)
    with page_directory() as temp:
        assert check(temp) == 0
        print("Per-user temporary directory read verified with the same restricted launcher", flush=True)
