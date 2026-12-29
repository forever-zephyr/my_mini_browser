"""Shared Release x64 compiler and source selection for MiniBlink 132 Actions."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

root = Path("upstream").resolve()
build = root / "build"
ns = "{http://schemas.microsoft.com/developer/msbuild/2003}"
out = Path("out")
cache = Path("objects")
cache.mkdir(exist_ok=True)
out.mkdir(exist_ok=True)
version = subprocess.check_output(["clang-cl", "--version"])
print(version.decode(), flush=True)

@lru_cache(None)
def project(name):
    path = build / (name + ".vcxproj")
    xml = ET.parse(path)
    opts = next(e.find(ns + "ClCompile") for e in xml.iter(ns + "ItemDefinitionGroup")
                if "Release|x64" in e.get("Condition", ""))
    args = ["clang-cl", "/nologo", "/c", "/MT", "/DUNICODE", "/D_UNICODE",
            "/bigobj", "/O1", "/Gy", "/Gw", "/w", "-mno-avx"]
    for tag, flag in [("PreprocessorDefinitions", "/D"), ("AdditionalIncludeDirectories", "/I")]:
        for value in opts.findtext(ns + tag).split(";"):
            if value and not value.startswith("%"):
                args.append(flag + value.replace("$(SolutionDir)", str(build) + "/"))
    files = []
    for item in xml.iter(ns + "ClCompile"):
        if not item.get("Include"):
            continue
        if any((not e.get("Condition") or "Release|x64" in e.get("Condition"))
               and e.text.lower() == "true" for e in item.findall(ns + "ExcludedFromBuild")):
            continue
        files.append((path.parent / item.get("Include")).resolve().relative_to(root))
    return args, files

def inputs():
    # Only one main, the full heap initializer, and no runtime snapshot loader.
    skip = {"generate-bytecodes-builtins-list.cc", "gen-regexp-special-case.cc", "torque.cc",
            "setup-isolate-deserialize.cc", "snapshot-external.cc", "turbofan-disabled.cc"}
    for name in ("v8/v8_1", "v8/v8_2", "v8/v8_3.vcxproj", "v8/v8_gen_x64_1",
                 "v8/v8_gen_x64_2", "v8/v8_gen_x64_3", "icu/icu"):
        for path in project(name)[1]:
            if path.name not in skip and "ia32" not in path.parts:
                yield name, path
    yield "v8/v8_2", Path("v8/src/snapshot/embedded/embedded-empty.cc")
    for name in ("chromium/chromium", "miniblink108/gen_1", "v8/v8_gin", "util/util"):
        for path in project(name)[1]:
            if "abseil-cpp" in path.parts or "crdtp" in path.parts:
                if path.name == "raw_logging_empty.cc":
                    path = path.with_name("raw_logging.cc")
                yield name, path
            if "zlib" in path.parts and (path.parent.name == "zlib" or path.name == "compression_utils_portable.cc"):
                yield name, path
    # The standalone tool's factory references every output backend, whereas
    # the browser's vcxproj only lists the host and generic writers.
    for platform in ("aix", "mac", "zos"):
        yield "v8/v8_2", Path(f"v8/src/snapshot/embedded/platform-embedded-file-writer-{platform}.cc")
    yield "chromium/chromium", Path("third_party/abseil-cpp/absl/base/internal/throw_delegate.cc")

def compile_file(item):
    name, path = item
    args = project(name)[0].copy()
    if path.suffix != ".c":
        args.append("/std:c++20")
    if path.name == "push_registers_asm_x64.cc":
        # This file uses %register operands. clang-cl 19 defaults to Intel syntax.
        args.append("/clang:-masm=att")
    if name == "skia/skia" and "opts_" in path.name.lower():
        # Parse both declarations of _xend before Skia's target pragma.
        args.append("/FIintrin.h")
    if path == Path("ui/gfx/font_util.cc"):
        # DirectWrite's header uses std::string but includes only string_view.
        args.append("/FIstring")
    key = sha256(version + repr((args, path.as_posix())).encode() + (root / path).read_bytes()).hexdigest()
    obj = cache / (key[:20] + ".obj")
    if obj.exists():
        return obj
    tmp = obj.with_suffix(".tmp.obj")
    proc = subprocess.run([*args, "/Fo" + str(tmp), str(root / path)], capture_output=True)
    if proc.returncode != 0:
        log = proc.stdout + proc.stderr
        print("FAILED", path, log.decode("utf-8", "replace")[:2000], flush=True)
        (out / (path.name + ".log")).write_bytes(log)
        return None
    tmp.replace(obj)
    return obj


def archive(prefix, index, units):
    print(f"{prefix} {index}: {len(units)} source files", flush=True)
    (out / f"{prefix}{index}.txt").write_text("".join(f"{p.as_posix()}\n" for _, p in units))
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = []
        for i, result in enumerate(pool.map(compile_file, units)):
            results.append(result)
            if i % 20 == 0:
                print(i, units[i][1], flush=True)
    if None in results:
        raise SystemExit(f"{results.count(None)} source files failed")
    rsp = Path("archive.rsp")
    rsp.write_text("\n".join(map(str, results)))
    subprocess.run(["lib.exe", "/nologo", f"/out:out/{prefix}{index}.lib", "@archive.rsp"], check=True)
