"""Small opt-in public compatibility check, separate from deterministic fixtures."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import sys

app = Path(sys.argv[1]).resolve()
cases = [
    ("https://example.org/", "Example Domain", "documentation"),
    ("https://www.iana.org/help/example-domains", "Example Domains", "example.org"),
]
for url, title, snippet in cases:
    with TemporaryDirectory() as home:
        env = dict(HOME=home, PATH="/usr/bin:/bin", LANG="C.UTF-8", MMB_FONT_DIR="/usr/share/fonts")
        for args, match in [(["--title"], title), ([], snippet)]:
            result = run([app, "-d", "--timeout", "35", *args, url], cwd=home, env=env,
                         capture_output=True, timeout=45)
            assert result.returncode == 0, (url, args, result.returncode, result.stderr[-600:])
            assert match.casefold() in result.stdout.decode().casefold(), (url, args, len(result.stdout))
            print(url, args or "body", len(result.stdout), "bytes, content verified", flush=True)
