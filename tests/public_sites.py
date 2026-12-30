"""Small opt-in public compatibility check, separate from deterministic fixtures."""
from bisect import bisect_right
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import re
import sys

app = Path(sys.argv[1]).resolve()
cases = [
    ("https://example.org/", "Example Domain", "documentation"),
    ("https://www.iana.org/help/example-domains", "Example Domains", "example.org"),
]
def diagnose(stderr):
    addresses = re.findall(r"\[0x([a-fA-F0-9]+)\]", stderr)
    print(stderr[:1500], flush=True)
    symbols = Path("linux-symbols.txt")
    if not addresses or not symbols.exists():
        return
    table = [(int(addr, 16), name) for addr, _, name in
             (line.split(maxsplit=2) for line in symbols.read_text(errors="replace").splitlines())]
    starts = [addr for addr, _ in table]
    for address in addresses[:30]:
        pc = int(address, 16)
        index = bisect_right(starts, pc - 1) - 1
        if index >= 0:
            start, name = table[index]
            label = run(["c++filt", name], capture_output=True, text=True).stdout.strip()
            print(hex(pc), label[:240], "+", hex(pc - start), flush=True)


failures = []
for url, title, snippet in cases:
    with TemporaryDirectory() as home:
        env = dict(HOME=home, PATH="/usr/bin:/bin", LANG="C.UTF-8", MMB_FONT_DIR="/usr/share/fonts")
        for args, match in [(["--title"], title), ([], snippet),
                            (["--allow-tcp-port", "443", "--title"], title),
                            (["--tcp-only", "--allow-tcp-port", "53", "--allow-tcp-port", "443", "--title"], title)]:
            result = run([app, "-d", "--timeout", "35", *args, url], cwd=home, env=env,
                         capture_output=True, timeout=45)
            ports = args.count("--allow-tcp-port")
            if (result.returncode or match.casefold() not in result.stdout.decode().casefold()
                    or (ports and f"outbound TCP ports: {ports}".encode() not in result.stderr)
                    or (b"Page network sockets restricted to TCP" in result.stderr) != ("--tcp-only" in args)):
                if not failures:
                    diagnose(result.stderr.decode(errors="replace"))
                failures.append((url, args, result.returncode, len(result.stdout)))
                continue
            print(url, args or "body", len(result.stdout), "bytes, content verified", flush=True)
if failures:
    raise SystemExit(f"Public page checks failed: {failures}")
