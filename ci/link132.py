"""Directly link the source-built kernel and verify an offline HTML page."""
from pathlib import Path
import subprocess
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
subprocess.run([str(exe.resolve())], cwd=exe.parent, check=True, timeout=90)
