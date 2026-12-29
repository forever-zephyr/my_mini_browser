"""Directly link the source-built kernel and verify an offline HTML page."""
from pathlib import Path
import subprocess
import bisect
import re
import sys
from embed132 import embed
from generate import libraries, link, run, system

libraries.extend(f"kernel{i}.lib" for i in range(20))
system.extend("setupapi crypt32 usp10 imm32 wldap32 dwmapi shcore mincore powrprof propsys gdi32 oleaut32 uuid comdlg32 winspool odbc32 odbccp32".split())
embed(Path("."))
run("clang", "-c", "embedded.S", "-o", "embedded.obj")
run("clang-cl", "/nologo", "/MT", "/O1", "/std:c++20", "/DWIN32", "/DENABLE_MB=1",
    "/I.", "/c", "../ci/page-check.cpp", "/Fopage-check.obj")
Path("standalone").mkdir(exist_ok=True)
exe = Path("standalone/page-check.exe")
link(str(exe), "page-check.obj", "setup-isolate-deserialize.obj", "snapshot-external.obj",
     "embedded.obj", "resources.obj", "YY_Thunks_x64.obj")
run("dumpbin", "/dependents", str(exe))
print("Kernel check bytes:", exe.stat().st_size, flush=True)
proc = subprocess.run([str(exe.resolve())], cwd=exe.parent, capture_output=True, timeout=90)
print((proc.stdout + proc.stderr).decode("utf-8", "replace")[-6000:])
if proc.returncode:
    table = Path(str(exe) + ".map").read_text(errors="replace")
    base = int(re.search(r"Preferred load address is ([0-9a-fA-F]+)", table).group(1), 16)
    symbols = sorted((int(addr, 16) - base, name) for name, addr in
                     re.findall(r"^\s+\w{4}:\w{8}\s+(\S+)\s+([0-9A-Fa-f]{16})\s", table, re.M))
    addresses = [s[0] for s in symbols]
    for frame in re.findall(rb"Frame ([a-f0-9]+)", proc.stderr):
        pc = int(frame, 16)
        idx = bisect.bisect_right(addresses, pc) - 1
        if idx >= 0:
            print("Stack:", symbols[idx][1][:230], "+", hex(pc - addresses[idx]))
    sys.exit(f"Page check failed: {proc.returncode:#x}")
