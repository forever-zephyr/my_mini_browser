"""Link and run the Windows host tool. Preserve command and exit diagnostics."""
from pathlib import Path
import subprocess
import sys
from embed132 import embed

libraries = [f"part{i}.lib" for i in range(12)]
system = ("kernel32 user32 advapi32 winmm dbghelp ws2_32 shlwapi shell32 ole32 psapi version ntdll bcrypt").split()

def run(*args):
    print("+", *args, flush=True)
    proc = subprocess.run(args)
    if proc.returncode:
        for path in Path(".").glob("*"):
            if path.suffix in (".exe", ".bin", ".S", ".dat"):
                print(path, path.stat().st_size)
        sys.exit(f"{args[0]} exited with {proc.returncode:#x}")

def link(output, *objects, gui=False):
    subsystem, main = ("windows", "wWinMain") if gui else ("console", "main")
    run("lld-link", "/nologo", "/errorlimit:0", "/out:" + output, "/subsystem:" + subsystem, "/opt:ref", "/opt:icf",
        "/stack:16777216", "/include:" + main, "/map:" + output + ".map", *objects, *libraries,
        *(name + ".lib" for name in system))

if __name__ == "__main__":
    for name in [*libraries, "icudtl.dat"]:
        print(name, Path(name).stat().st_size)
    link("mksnapshot.exe", "mksnapshot.obj")
    for line in Path("mksnapshot.exe.map").read_text(errors="replace").splitlines():
        if " main " in line:
            print("Linked entry:", line)
    run(str(Path("mksnapshot.exe").resolve()), "--startup-blob=snapshot_blob.bin", "--embedded-src=embedded.S",
        "--embedded-variant=Default", "--profile-deserialization", "--target-arch=x64", "--target-os=win")
    for path in ["snapshot_blob.bin", "embedded.S"]:
        if Path(path).stat().st_size < 1024:
            sys.exit("Incomplete " + path)
        run("certutil", "-hashfile", path, "SHA256")
    run("clang", "-c", "embedded.S", "-o", "embedded.obj")
    embed(Path("."))
    Path("standalone").mkdir(exist_ok=True)
    exe = "standalone/v8-check.exe"
    link(exe, "v8-check.obj", "setup-isolate-deserialize.obj", "snapshot-external.obj", "embedded.obj", "resources.obj")
    run("dumpbin", "/dependents", exe)
    subprocess.run([str(Path(exe).resolve())], cwd="standalone", check=True, timeout=90)
