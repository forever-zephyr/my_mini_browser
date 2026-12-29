"""Map app-relative return addresses from this project's developer APK logs."""
from bisect import bisect_right
from pathlib import Path
import re
import subprocess
import sys

offsets = list(dict.fromkeys(int(s, 16) for s in re.findall(
    r"native frame [^\r\n]+?libmmb\.so \+ 0x([0-9a-f]+)", Path(sys.argv[1]).read_text(errors="replace"))))
entries = []
for line in Path("diagnostics/app/native-symbols.txt").read_text(errors="replace").splitlines():
    m = re.fullmatch(r"([0-9a-fA-F]+) [TtWw] (.+)", line)
    if m:
        entries.append((int(m[1], 16), m[2]))
positions = [address for address, _ in entries]
if not entries or not offsets or positions != sorted(positions):
    sys.exit("Missing native frames or symbol list")
for pc in offsets:
    i = bisect_right(positions, pc - 1) - 1
    if i < 0:
        sys.exit("Address outside module")
    address, name = entries[i]
    label = subprocess.check_output(["c++filt", name], text=True).strip()
    print(hex(pc), label[:280], "+", hex(pc - address))
