"""Inventory upstream port inputs without executing the legacy build scripts."""
import json
from pathlib import Path
import re

root = Path("upstream")
report = {}
for name in ("blink", "chromium", "gen", "icu", "openssl", "skia", "util", "v8_108", "v8_108_gen"):
    path = root / "fastmake/buildcfg" / (name + "_build.js")
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    # Literal entries only. The scripts also contain conditionals and variable expansions.
    entries = sorted(set(re.findall(r'^\s*"\$\{srcPath\}/([^"$]+\.(?:cc|cpp|c|S))"', text, re.M)))
    missing = [p for p in entries if not (root / p).is_file()]
    report[name] = {"literal_entries": len(entries), "absent": missing}
    print(name, len(entries), "literal paths,", len(missing), "absent", missing[:3])
for path in ("gen/v8x64linux", "gen/v8arm64linux", "gen/v8arm64android", "gen/v8x64win",
             "content/resources/embedded_linux_x64.cc", "content/resources/V8108SnapshotBlobBinX64Linux.cpp"):
    report[path] = (root / path).exists()
    print(path, report[path])
Path("inventory.json").write_text(json.dumps(report, indent=2))
