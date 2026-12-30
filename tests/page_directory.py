"""Synthetic browser fixtures owned by the runner user, separate from server keys."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import re
import subprocess
import sys


@contextmanager
def page_directory(parent=None, *, seed_profile=False):
    with TemporaryDirectory(dir=parent) as root:
        if sys.platform == "win32":
            if os.environ.get("GITHUB_ACTIONS") != "true":
                raise RuntimeError("Use a disposable Windows Actions runner")
            # On an elevated runner, the owner in Python's private temporary
            # directory ACL can be Administrators. Grant just the current user
            # access to this new directory before creating its test files.
            identity = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"])
            sid, = re.findall(rb"S-1-[0-9-]+", identity)
            # Tests that seed a profile before the GUI starts must not
            # inherit unrelated full-control grants from the runner's TEMP.
            # Other tests let the GUI create its own protected directories.
            acl = ["/inheritance:r"] if parent is not None or seed_profile else []
            rights = "F" if seed_profile else "M"
            subprocess.run(["icacls", root, *acl, "/grant", "*"+sid.decode("ascii")+":(OI)(CI)"+rights],
                           check=True, stdout=subprocess.DEVNULL)
        yield root


if __name__ == "__main__":
    probe = Path(sys.argv[1]).resolve()

    def check(root):
        sample = Path(root) / "trust-test.txt"
        pem = subprocess.check_output(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048",
                                       "-keyout", os.devnull, "-days", "1", "-subj", "/CN=localhost"],
                                      stderr=subprocess.DEVNULL, timeout=15)
        sample.write_bytes(b"# host-only\n"+pem+b"# host-only\n"+pem+b"# host-only\n")
        profile = Path(root) / 'settings.mmb'
        download = Path(root) / 'attachment.bin'
        for path in (profile, download):
            path.write_bytes(b'host')
        folder = Path(root) / 'website'
        folder.mkdir()
        (folder/'unrelated.txt').write_bytes(b'other')
        os.link(profile, folder/'linked.txt')
        result = subprocess.run([probe], env=dict(os.environ, LOCALAPPDATA=root,
                                                  MMB_CA_FILE=str(sample)), timeout=45)
        assert not (Path(root)/'outside.tmp').exists()
        for path in (profile, download):
            assert path.read_bytes() == b'host'
            path.write_bytes(b'still writable by host')
        return result.returncode

    with page_directory() as temp:
        result = check(temp)
        assert result == 0, result
        print("Per-user private files denied with the browser launcher", flush=True)
