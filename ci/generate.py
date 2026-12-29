"""Link and run the Windows host tool. Preserve command and exit diagnostics."""
from pathlib import Path
import subprocess
import sys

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

def link(output, *objects):
    run("lld-link", "/nologo", "/out:" + output, "/subsystem:console", "/opt:ref", "/opt:icf",
        "/stack:16777216", "/include:main", "/map:" + output + ".map", *objects, *libraries,
        *(name + ".lib" for name in system))

if __name__ == "__main__":
    for name in [*libraries, "icudtl.dat"]:
        print(name, Path(name).stat().st_size)
    # Earlier shards also contain the Torque language server's main.
    # Select the archive containing mksnapshot before resolving the entry point.
    owners = [lib for lib in libraries if "v8/src/snapshot/mksnapshot.cc" in
              Path(lib).with_suffix(".txt").read_text().splitlines()]
    if len(owners) != 1:
        sys.exit("Expected one V8 snapshot entry point")
    libraries.remove(owners[0])
    libraries.insert(0, owners[0])
    link("mksnapshot.exe")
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
