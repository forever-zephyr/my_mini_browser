"""Build native ELF V8 archives from MiniBlink's current, not mb108, manifests."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import os
import re
import shlex
import subprocess as sp
import sys
import xml.etree.ElementTree as ET
from elf_manifest import project

target = os.environ["TARGET"]
if target not in ("linux", "android"):
    raise ValueError(target)
android = target == "android"
arch = "arm64" if android else "x64"
parts = 12
root = Path("upstream")
out = Path("out")
cache = Path("objects")
ndk = Path(os.environ["ANDROID_NDK_HOME"]) / "toolchains/llvm/prebuilt/linux-x86_64/bin" if android else None
cc = str(ndk / "aarch64-linux-android26-clang") if android else "clang"
cxx = cc + "++"
ns = "{http://schemas.microsoft.com/developer/msbuild/2003}"
special = {"mksnapshot.cc", "setup-isolate-deserialize.cc", "snapshot-external.cc", "v8-check.cpp"}


def sources():
    projects = ["v8/v8_1", "v8/v8_2", "v8/v8_3.vcxproj", "v8/v8_gen_x64_1",
                "v8/v8_gen_x64_2", "v8/v8_gen_x64_3", "icu/icu"]
    exclude = {"generate-bytecodes-builtins-list.cc", "gen-regexp-special-case.cc", "torque.cc",
               "torque-language-server.cc", "turbofan-disabled.cc", "stack_trace_win.cc",
               "platform-win32.cc", "unwinding-info-win64.cc", "push_registers_asm_x64.cc",
               "handler-inside-win.cc", "handler-outside-win.cc"}
    for name in projects:
        for src in project(name):
            if src.name in exclude or src.name.startswith("etw-") or "ia32" in src.parts:
                continue
            if android and ("x64" in src.parts or "shared-ia32-x64" in src.parts):
                continue
            yield src
    for name in ("chromium/chromium", "miniblink108/gen_1", "v8/v8_gin", "util/util"):
        for src in project(name):
            if "abseil-cpp" in src.parts or "crdtp" in src.parts:
                yield src.with_name("raw_logging.cc") if src.name == "raw_logging_empty.cc" else src
            if "zlib" in src.parts and (src.parent.name == "zlib" or src.name == "compression_utils_portable.cc"):
                yield src
    yield Path("third_party/abseil-cpp/absl/base/internal/throw_delegate.cc")
    for name in ("snapshot/embedded/embedded-empty.cc", "base/platform/platform-linux.cc",
                 "base/platform/platform-posix.cc", "base/platform/platform-posix-time.cc",
                 "trap-handler/handler-inside-posix.cc", "trap-handler/handler-outside-posix.cc",
                 "base/debug/stack_trace_" + ("android" if android else "posix") + ".cc"):
        yield Path("v8/src") / name
    for platform in ("mac", "aix", "zos"):
        yield Path(f"v8/src/snapshot/embedded/platform-embedded-file-writer-{platform}.cc")
    if android:
        for directory in ("builtins", "codegen", "compiler/backend", "deoptimizer", "diagnostics",
                          "execution", "heap/base/asm", "maglev", "regexp"):
            for src in sorted((root / "v8/src" / directory / "arm64").glob("*.cc")):
                if "simulator" not in src.name:
                    yield src.relative_to(root)
    else:
        yield Path("v8/src/heap/base/asm/x64/push_registers_asm.cc")
    yield Path("../ci/v8-check.cpp")


def flags():
    xml = ET.parse(root / "build/v8/v8_1.vcxproj")
    opts = next(e.find(ns + "ClCompile") for e in xml.iter(ns + "ItemDefinitionGroup")
                if "Release|x64" in e.get("Condition", ""))
    defs = opts.findtext(ns + "PreprocessorDefinitions").split(";")
    omit = ("V8_TARGET_", "V8_HOST_", "V8_WIN", "V8_ENABLE_ETW", "V8_ENABLE_SYSTEM_INSTRUMENTATION")
    macros = [v for v in defs if v.startswith(("V8_", "CPPGC_")) and not v.startswith(omit)]
    if android:
        macros = [v for v in macros if v not in ("V8_ENABLE_WASM_SIMD256_REVEC", "V8_ENABLE_BUILTIN_JUMP_TABLE_SWITCH")]
        macros += ["ANDROID", "V8_ANDROID_LOG_STDOUT"]
    macros += ["V8_TARGET_ARCH_" + arch.upper(), "V8_TARGET_OS_" + target.upper(),
               "NDEBUG", "U_STATIC_IMPLEMENTATION", "U_DEFINE_FALSE_AND_TRUE", "U_ENABLE_DYLOAD=0",
               "ICU_UTIL_DATA_IMPL=0", "HAVE_UNISTD_H", "_GNU_SOURCE"]
    includes = ["third_party/icu/source/common", "third_party/icu/source/i18n", "gen/v8x64win", "gen",
                ".", "v8", "v8/include", "third_party/abseil-cpp", "third_party/fp16/src/include", "third_party/zlib"]
    return ["-O1", "-w", "-fPIC", "-ffunction-sections", "-fdata-sections", "-ferror-limit=3",
            *["-D" + v for v in macros], *["-I" + p for p in includes]]


def compile_part(index):
    out.mkdir(exist_ok=True)
    cache.mkdir(exist_ok=True)
    if not 0 <= index < parts:
        raise ValueError(index)
    units = list(dict.fromkeys(sources()))
    if len(units) < 1900 or {p.name for p in units} & special != special:
        raise ValueError((len(units), special - {p.name for p in units}))
    for src in units:
        if src.suffix not in (".c", ".cpp", ".cc") or not (root / src).is_file():
            raise ValueError(f"Missing or unexpected source: {src}")
    for file in (root / "gen/v8x64win/src/inspector/protocol").glob("*"):
        if file.suffix in (".h", ".cpp"):
            file.write_bytes(file.read_bytes().replace(b"inspector_protocol\\crdtp/", b"inspector_protocol/crdtp/"))
    isolate = root / "v8/src/execution/isolate.cc"
    code = isolate.read_text(encoding="utf-8-sig").replace("#include <windows.h>", "")
    code, count = re.subn(r"    char output\[1[02]0\] = \{ 0 \};\n    sprintf[^\n]+\n    OutputDebugStringA\(output\);", "", code)
    if count != 2:
        raise ValueError("Review isolate diagnostics")
    isolate.write_text(code)
    if android:
        asm = root / "v8/src/heap/base/asm/arm64/push_registers_asm_arm64.cc"
        asm.write_bytes(asm.read_bytes().replace(b"defined(_M_ARM64)", b"defined(__aarch64__)"))
    opts = flags()
    version = sp.check_output([cxx, "--version"])
    print(target, arch, version.decode(), len(units), shlex.join(opts), flush=True)
    batch = units[index::parts]
    (out / f"part{index}.txt").write_text("".join(str(p) + "\n" for p in batch))
    failed = []
    def compile_one(path):
        args = [cc, "-std=gnu11"] if path.suffix == ".c" else [cxx, "-std=c++20", "-fno-rtti", "-fno-exceptions"]
        args += opts
        if "icu" in path.parts:
            args += ["-DU_COMMON_IMPLEMENTATION", "-DU_I18N_IMPLEMENTATION", "-DU_IO_IMPLEMENTATION"]
        if "icu" in path.parts or path.name == "class-debug-readers.cc":
            args.remove("-fno-rtti")
        if "abseil-cpp" in path.parts:
            args = [arg for arg in args if arg != "-fno-exceptions"]
        args += ["-c", str(path)]
        key = sha256(version + repr(args).encode() + (root / path).read_bytes()).hexdigest()
        obj = cache / (key + ".o")
        if not obj.exists():
            tmp = obj.with_suffix(".tmp")
            proc = sp.run([*args, "-o", "../" + str(tmp)], cwd=root, capture_output=True)
            if proc.returncode:
                msg = proc.stderr.decode(errors="replace")
                print("FAILED", path, msg[:1300], flush=True)
                (out / (path.name + ".log")).write_text(shlex.join(args) + "\n" + msg)
                failed.append(path)
                return None
            tmp.replace(obj)
        if path.name in special:
            (out / (path.stem + ".o")).write_bytes(obj.read_bytes())
            return None
        return obj
    objects = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for offset in range(0, len(batch), 12):
            if len(failed) >= 8:
                break
            objects += [obj for obj in pool.map(compile_one, batch[offset:offset+12]) if obj]
            print("Progress", offset + 12, "/", len(batch), "errors", len(failed), flush=True)
    if failed:
        sys.exit("Failed sources: " + ", ".join(map(str, failed)))
    sp.run(["ar", "rcs", out / f"part{index}.a", *objects], check=True)


if __name__ == "__main__":
    compile_part(int(sys.argv[1]))
