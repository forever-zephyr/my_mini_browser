"""Directly link the source-built kernel and verify an offline HTML page."""
from pathlib import Path
import subprocess
import bisect
import re
import sys
from embed132 import embed
from generate import libraries, link, run, system


def verify_imports(path):
    # Direct imports measured on the native x64 builds. A new DLL needs
    # review even if it happens to be installed on a hosted Windows image.
    allowed = set(("kernel32 user32 advapi32 dbghelp ws2_32 shell32 ole32 psapi gdi32 winmm "
                   "shlwapi imm32 comdlg32 usp10 crypt32 wldap32 comctl32").split())
    report = subprocess.check_output(["dumpbin", "/dependents", str(path)], text=True, errors="replace")
    imports = set(re.findall(r"^\s*([\w.\-]+)\.dll\s*$", report.lower(), re.MULTILINE))
    print(path, "DLL imports:", sorted(imports), flush=True)
    if "iphlpapi" in imports:
        # The source build imports one interface metadata query from IP Helper.
        # Only inspect the import rows. The summary also contains section names.
        detail = subprocess.check_output(["dumpbin", "/imports:iphlpapi.dll", str(path)],
                                         text=True, errors="replace")
        print(detail, flush=True)
        rows = detail.partition("Index of first forwarder reference")[2].partition("  Summary")[0].strip()
        if not re.fullmatch(r"[0-9A-Fa-f]+[ \t]+GetIfEntry", rows):
            sys.exit(f"Unexpected IP Helper imports for {path}: {rows!r}")
        allowed.add("iphlpapi")
    if not {"kernel32", "user32"} <= imports or imports - allowed:
        sys.exit(f"Unexpected platform dependencies for {path}: {sorted(imports - allowed)}")


def verify_network(path):
    # Check the actual retained implementations, including those reached
    # only through the static HTTP client. Ignore discarded archive members.
    table = Path(str(path) + ".map").read_text(errors="replace").splitlines()
    for symbol, library in (("curl_easy_init", "libcurl"), ("SSL_new", "libssl"),
                            ("EVP_MD_CTX_new", "libcrypto"), ("mmb_net_inflate", "zlib"),
                            ("mmb_net_BrotliDecoderDecompressStream", "brotlidec")):
        rows = [line for line in table if " " + symbol + " " in line]
        print("Network provider:", symbol, rows[:2], flush=True)
        if not rows or any(not re.search(r"\b" + library + r"(?:\.lib)?:", line, re.I) for line in rows):
            sys.exit(f"Unexpected provider of {symbol} in {path}")
    if not any(" mmbWaitForBytes " in line and "boundary-10.obj" in line for line in table):
        sys.exit(f"Missing synchronized data pipe reader in {path}")
    print("Data pipe reader from boundary-10.obj:", path, flush=True)
    if not any("BindDomStorage@DomStorageProviderImpl" in line and "boundary-12.obj" in line for line in table):
        sys.exit(f"Missing updated website data provider in {path}")
    print("Website data provider from boundary-12.obj:", path, flush=True)
    if not any("setCookiesFromDOM@WebCookieJarImpl" in line and "boundary-13.obj" in line for line in table):
        sys.exit(f"Missing updated DOM cookie writer in {path}")
    print("DOM cookie writer from boundary-13.obj:", path, flush=True)
    if not any("DidFinishLoading@BlobLoader@WebSocketChannelCurl" in line and "boundary-9.obj" in line for line in table):
        sys.exit(f"Missing WebSocket Blob reader in {path}")
    print("WebSocket Blob reader from boundary-9.obj:", path, flush=True)
    if not any("read@BlobEntry@content" in line and "boundary-14.obj" in line for line in table):
        sys.exit(f"Missing nested Blob reader in {path}")
    print("Nested Blob reader from boundary-14.obj:", path, flush=True)
    if not any("ShowContextMenu@LocalFrameHostImpl" in line and "boundary-15.obj" in line for line in table):
        sys.exit(f"Missing updated Windows frame host in {path}")
    print("Context menu host from boundary-15.obj:", path, flush=True)
    if not any("GetCachedArea@StorageNamespace" in line and "boundary-16.obj" in line for line in table):
        sys.exit(f"Missing partitioned Web Storage cache in {path}")
    print("Web Storage cache from boundary-16.obj:", path, flush=True)
    for symbol, index in (("GetCookiesString@RestrictedCookieManagerImpl", 17),
                          ("clientHandshakeMessage@WebSocketHandshake", 18),
                          ("DidStartLoadingResponseBody@BodyLoaderClient", 19),
                          ("WillFollowRedirect@BodyLoaderClient", 19),
                          ("attachCookieTransfer@mbnet", 13)):
        if not any(symbol in line and f"boundary-{index}.obj" in line for line in table):
            sys.exit(f"Missing {symbol} from boundary-{index}.obj in {path}")
        print("Cookie context", symbol, index, path, flush=True)
    if path.name == "MyMiniBrowser.exe":
        for entry in ("mmbPendingFiles", "mmbAnswerFiles"):
            if not any(f" {entry} " in line and "boundary-20.obj" in line for line in table):
                sys.exit(f"Missing file input entry {entry}")
        print("Native file picker from boundary-20.obj:", path, flush=True)
        if not any(" mmbTakeTabLink " in line and "boundary-21.obj" in line for line in table):
            sys.exit(f"Missing GUI tab link bridge in {path}")
        if not any(" mmbLoadCrossSiteLink " in line and "boundary-1.obj" in line for line in table):
            sys.exit(f"Missing cross-site link loader in {path}")
        if not any(" mmbPageTrust " in line and "boundary-3.obj" in line for line in table):
            sys.exit("Missing page CA bundle transfer")
        print("Page CA bundle from boundary-3.obj:", path, flush=True)
        if not any(" mmbCookieProfile " in line and "boundary-13.obj" in line for line in table):
            sys.exit("Missing browser cookie profile bridge")
        print("Cookie profile from boundary-13.obj:", path, flush=True)
        if not any(" mmbStorageStatus " in line and "boundary-12.obj" in line for line in table):
            sys.exit(f"Missing website storage status in {path}")
        print("Website storage status from boundary-12.obj:", path, flush=True)
        if not any(" mmbRetryStorage " in line and "boundary-12.obj" in line for line in table):
            sys.exit(f"Missing website storage retry in {path}")
        print("Website storage retry from boundary-12.obj:", path, flush=True)
        if not any(" mmbPageVisible " in line and "boundary-1.obj" in line for line in table):
            sys.exit("Missing GUI page visibility bridge")
        print("Page visibility from boundary-1.obj:", path, flush=True)
    if not any("Load@WebLocalFrameImpl" in line and "boundary-22.obj" in line for line in table):
        sys.exit(f"Missing initial navigation origin fix in {path}")
    print("Initial navigation origin fix from boundary-22.obj:", path, flush=True)


archives = [f"kernel{i}.lib" for i in range(20)]
boundary = sorted(str(path) for path in Path(".").glob("boundary-*.obj"))
if boundary != sorted(f"boundary-{i}.obj" for i in range(23)):
    sys.exit("Missing browser boundary objects")
view_archive, = [a for a in archives if "content/browser/MbWebview.cpp" in Path(a).with_suffix(".txt").read_text()]
marker = Path(Path(view_archive).stem + ".defaults")
if not marker.is_file() or marker.read_text().strip() != "restricted-v1":
    sys.exit(f"Rebuild {view_archive} with the restricted view defaults before relinking")
# Older archives also contained the Android definition of NativeTheme.
windows, = [a for a in archives if "/layout_theme_win.cc" in Path(a).with_suffix(".txt").read_text()]
libraries.extend([windows, *(a for a in archives if a != windows)])
libraries.extend("../net/lib/" + name + ".lib" for name in
                 ("libcurl", "libssl", "libcrypto", "zlib", "brotlidec", "brotlicommon"))
system.extend(("normaliz", "iphlpapi"))
system.extend("setupapi crypt32 usp10 imm32 wldap32 dwmapi shcore mincore powrprof propsys gdi32 oleaut32 uuid comdlg32 winspool odbc32 odbccp32".split())
embed(Path("."))
run("clang", "-c", "embedded.S", "-o", "embedded.obj")
run("clang-cl", "/nologo", "/MT", "/O1", "/std:c++20", "/DWIN32", "/DENABLE_MB=1",
    "/I.", "/c", "../ci/page-check.cpp", "/Fopage-check.obj")
Path("standalone").mkdir(exist_ok=True)
exe = Path("standalone/page-check.exe")
link(str(exe), "page-check.obj", "pipe-check.obj", *boundary, "setup-isolate-deserialize.obj", "snapshot-external.obj",
     "embedded.obj", "resources.obj", "YY_Thunks_x64.obj")
verify_imports(exe)
verify_network(exe)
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

for name in ("profile", "webdav", "site_files", "profile-test"):
    source = "../tests/profile.cpp" if name == "profile-test" else "../core/" + name + ".cpp"
    run("clang-cl", "/nologo", "/MT", "/O1", "/std:c++20", "/utf-8", "/EHsc", "/DWIN32",
        "/DUNICODE", "/D_UNICODE", "/I.", "/c", source, "/Fo" + name + ".obj")
link("profile-test.exe", "profile-test.obj", "profile.obj", "webdav.obj", "YY_Thunks_x64.obj",
     "setup-isolate-deserialize.obj", "snapshot-external.obj", "embedded.obj", "resources.obj")
subprocess.run([sys.executable, "../tests/dav_server.py", "profile-test.exe"], check=True, timeout=90)
app = Path("standalone/MyMiniBrowser.exe")
run("clang-cl", "/nologo", "/MT", "/O1", "/std:c++20", "/utf-8", "/EHsc", "/DWIN32",
    "/DUNICODE", "/D_UNICODE", "/DENABLE_MB=1", "/I.", "/c", "../windows/main.cpp", "/Fobrowser.obj")
link(str(app), "browser.obj", *boundary, "profile.obj", "webdav.obj", "site_files.obj", "v8-memory.obj", "setup-isolate-deserialize.obj", "snapshot-external.obj",
     "embedded.obj", "resources.obj", "YY_Thunks_x64.obj", "comctl32.lib", "/manifest:embed", gui=True)
verify_imports(app)
verify_network(app)
print("Unpacked UI bytes:", app.stat().st_size, flush=True)
try:
    subprocess.run([str(app.resolve()), "--check"], cwd=app.parent, check=True, timeout=90)
finally:
    log = app.parent / "gui-check.log"
    if log.is_file():
        print(log.read_text(errors="replace")[-2000:], flush=True)
subprocess.run([sys.executable, "../../tests/navigation.py", app.name], cwd=app.parent, check=True, timeout=135)
print("Win32 navigation field, title and Blink child window: OK", flush=True)
