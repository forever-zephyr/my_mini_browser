"""Directly link the source-built kernel and verify an offline HTML page."""
from pathlib import Path
import subprocess
import bisect
import re
import sys
from embed132 import embed
from generate import libraries, link, run, system

archives = [f"kernel{i}.lib" for i in range(20)]
boundary = sorted(str(path) for path in Path(".").glob("boundary-*.obj"))
if len(boundary) != 6:
    sys.exit("Missing browser boundary objects")
view_archive, = [a for a in archives if "content/browser/MbWebview.cpp" in Path(a).with_suffix(".txt").read_text()]
marker = Path(Path(view_archive).stem + ".defaults")
if not marker.is_file() or marker.read_text().strip() != "restricted-v1":
    sys.exit(f"Rebuild {view_archive} with the restricted view defaults before relinking")
# Older archives also contained the Android definition of NativeTheme.
windows, = [a for a in archives if "/layout_theme_win.cc" in Path(a).with_suffix(".txt").read_text()]
libraries.extend([windows, *(a for a in archives if a != windows)])
system.extend("setupapi crypt32 usp10 imm32 wldap32 dwmapi shcore mincore powrprof propsys gdi32 oleaut32 uuid comdlg32 winspool odbc32 odbccp32".split())
embed(Path("."))
run("clang", "-c", "embedded.S", "-o", "embedded.obj")
run("clang-cl", "/nologo", "/MT", "/O1", "/std:c++20", "/DWIN32", "/DENABLE_MB=1",
    "/I.", "/c", "../ci/page-check.cpp", "/Fopage-check.obj")
Path("standalone").mkdir(exist_ok=True)
exe = Path("standalone/page-check.exe")
link(str(exe), "page-check.obj", *boundary, "setup-isolate-deserialize.obj", "snapshot-external.obj",
     "embedded.obj", "resources.obj", "YY_Thunks_x64.obj")
run("dumpbin", "/dependents", str(exe))
for line in Path(str(exe) + ".map").read_text(errors="replace").splitlines():
    if "?NativeTheme@LayoutTheme@blink@@" in line:
        print("Selected theme:", line, flush=True)
        if Path(windows).stem + ":" not in line:
            sys.exit("Unexpected Blink theme implementation")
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

for name in ("profile", "webdav", "profile-test"):
    source = "../tests/profile.cpp" if name == "profile-test" else "../core/" + name + ".cpp"
    run("clang-cl", "/nologo", "/MT", "/O1", "/std:c++20", "/utf-8", "/EHsc", "/DWIN32",
        "/DUNICODE", "/D_UNICODE", "/I.", "/c", source, "/Fo" + name + ".obj")
link("profile-test.exe", "profile-test.obj", "profile.obj", "webdav.obj", "YY_Thunks_x64.obj",
     "setup-isolate-deserialize.obj", "snapshot-external.obj", "embedded.obj", "resources.obj")
subprocess.run([sys.executable, "../tests/dav_server.py", "profile-test.exe"], check=True, timeout=90)
app = Path("standalone/MyMiniBrowser.exe")
run("clang-cl", "/nologo", "/MT", "/O1", "/std:c++20", "/utf-8", "/EHsc", "/DWIN32",
    "/DUNICODE", "/D_UNICODE", "/DENABLE_MB=1", "/I.", "/c", "../windows/main.cpp", "/Fobrowser.obj")
link(str(app), "browser.obj", *boundary, "profile.obj", "webdav.obj", "v8-memory.obj", "setup-isolate-deserialize.obj", "snapshot-external.obj",
     "embedded.obj", "resources.obj", "YY_Thunks_x64.obj", "comctl32.lib", "/manifest:embed", gui=True)
run("dumpbin", "/dependents", str(app))
print("Unpacked UI bytes:", app.stat().st_size, flush=True)
subprocess.run([str(app.resolve()), "--check"], cwd=app.parent, check=True, timeout=90)
subprocess.run([sys.executable, "../../tests/navigation.py", app.name], cwd=app.parent, check=True, timeout=135)
print("Win32 navigation field, title and Blink child window: OK", flush=True)
