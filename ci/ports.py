"""Inventory upstream port inputs without executing the legacy build scripts."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess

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

# Compile rather than just listing missing files. These diagnostics target the
# actual API entry and renderer and are distinct from the shared C++ self-test.
cfg = (root / "fastmake/buildcfg/blink_build.js").read_text(errors="replace")
flags = re.findall(r'^\s*"(-D[^"]+)"', cfg.split('"cmd":[')[-1], re.M)
paths = re.findall(r'^\s*"\$\{srcPath\}/([^"$]*)"', cfg.split("...constVal.includePaths,")[-1].split("],")[0], re.M)
includes = list(dict.fromkeys([".", "linux", "gen", "v8", "v8/include", "third_party/fp16/src/include",
                               "base/allocator/partition_allocator/src", "gen/base/allocator/partition_allocator/src",
                               "third_party/zlib", "third_party/boringssl/src/include", *paths]))
ndk = Path(os.environ["ANDROID_NDK_HOME"]) / "toolchains/llvm/prebuilt/linux-x86_64/bin"
gtk = []
if os.environ.get("WITH_GTK") == "true":
    gtk = shlex.split(subprocess.check_output(["pkg-config", "--cflags", "gtk+-3.0"], text=True))
results = {}
for target, compiler in [("linux", "clang++"), ("android", str(ndk / "aarch64-linux-android26-clang++"))]:
    opts = ["-std=c++20", "-fms-extensions", "-DNDEBUG", "-w", "-ferror-limit=4"]
    opts += ["-I" + item for item in includes]
    opts += [f for f in flags if not f.startswith(("-DV8_OS_", "-DV8_TARGET_", "-DOS_LINUX", "-DUSE_GLIB"))]
    if target == "linux":
        opts += ["-DV8_TARGET_ARCH_X64", "-DV8_TARGET_OS_LINUX", "-DOS_LINUX", "-DOS_LINUX_FOR_WIN", "-DUSE_GLIB", *gtk]
    else:
        opts += ["-DV8_TARGET_ARCH_ARM64", "-DV8_TARGET_OS_ANDROID", "-DOS_ANDROID"]
    for unit in ("v8/src/base/platform/platform-posix.cc", "mbvip/core/mb.cpp", "content/renderer/RenderThreadImpl.cpp"):
        name = target + "-" + Path(unit).stem
        argv = [compiler, *opts, "-c", unit, "-o", "../" + name + ".o"]
        proc = subprocess.run(argv, cwd=root, capture_output=True, text=True, errors="replace")
        results[name] = {"status": proc.returncode, "command": argv, "diagnostics": proc.stderr}
        reason = next((s for s in proc.stderr.splitlines() if "error:" in s), "")
        print(name, "compiled" if proc.returncode == 0 else "blocked", reason, flush=True)
        if proc.returncode:
            print(proc.stderr[:1600], flush=True)
Path("port-builds.json").write_text(json.dumps(results, indent=2))
if any(entry["status"] for entry in results.values()):
    raise SystemExit("Port build incomplete. See port-builds.json for the exact commands and diagnostics.")
