"""Compile a deterministic slice of the complete MiniBlink source inventory."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import shlex
import subprocess as sp
import xml.etree.ElementTree as ET
from elf_manifest import ns, root

part = int(os.environ["PART"])
target = os.environ["TARGET"]
repair = os.getenv("REPAIR") == "1"
assert target in ("linux", "android") and (part == 20 if repair else 0 <= part < 20)
cc = "clang"
if target == "android":
    cc = os.environ["ANDROID_NDK_HOME"] + "/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android26-clang"
version = sp.check_output([cc, "--version"])
opts = json.loads(Path(f"compile-{target}.json").read_text())
opts = [v for v in opts if not v.startswith(("-std=", "-ferror-limit=", "-DBUILDING_UV_SHARED"))]
opts += ["-fPIC", "-Oz", "-fdata-sections", "-ffunction-sections", "-ferror-limit=3",
         "-Igen/v8x64win", "-Ithird_party/icu/source/common", "-Ithird_party/icu/source/i18n",
         "-Ithird_party/skia", "-Ithird_party/harfbuzz-ng/src/src", "-Ithird_party/abseil-cpp"]
inventory = json.loads(Path(f"manifest-{target}.json").read_text())
units = inventory["sources"]
units["../ci/elf-page.cpp"] = "platform"
from elf_revision import revise
changed = revise(root, inventory.get("host", target), units, android=target == "android")
if repair:
    from elf_repair import select
    batch = select(units, changed)
else:
    batch = [src for src in units if int(sha256(src.encode()).hexdigest(), 16) % 20 == part]
output = Path("compiled")
cache = Path("objects")
output.mkdir(exist_ok=True)
cache.mkdir(exist_ok=True)


@lru_cache(None)
def project_flags(name):
    if name in ("generated", "platform"):
        return []
    xml = ET.parse(root / "build" / (name + ".vcxproj"))
    release = next(e.find(ns + "ClCompile") for e in xml.iter(ns + "ItemDefinitionGroup")
                   if "Release|x64" in e.get("Condition", ""))
    paths = release.findtext(ns + "AdditionalIncludeDirectories", "").replace("\\", "/").split(";")
    flags = ["-I" + p.removeprefix("$(SolutionDir)../") for p in paths
             if p.startswith("$(SolutionDir)../") and not re.search(r"/win(?:dows)?(?:/|$)", p)]
    if name == "skia/skia":
        flags += ["-D" + d for d in release.findtext(ns + "PreprocessorDefinitions").split(";")
                  if d.startswith(("SK_", "SKIA_", "SKCMS_")) and not d.startswith("SK_GDI_")]
    if name == "util/util":
        flags += ["-DAVIF_CODEC_DAV1D", "-DCPU_NO_SIMD", "-DPNG_SET_OPTION_SUPPORTED",
                  "-D_FILE_OFFSET_BITS=64", "-DBITDEPTH=8"]
    return flags


@lru_cache(None)
def digest(path):
    return sha256((root / path).read_bytes()).hexdigest()


def compile_one(src):
    args = [cc, "-std=gnu11"] if src.endswith(".c") else [cc + "++", "-std=c++20"]
    args += opts + project_flags(units[src])
    if src.endswith(("/v8_script_value_deserializer.cc", "/v8_script_value_serializer.cc", "/v8_initializer.cc",
                     "/v8_script_value_deserializer_for_modules.cc", "/v8_script_value_serializer_for_modules.cc")):
        args.append("-fno-rtti")
    if target == "android" and src == "../ci/elf-page.cpp":
        args += ["-fno-emulated-tls", "-ftls-model=local-exec"]
    if src.startswith("third_party/libwebp/"):
        args.insert(2, "-Ithird_party/libwebp/src")
    if src.startswith(("third_party/libxml/", "third_party/libxslt/")):
        args[2:2] = ["-I" + "/".join(src.split("/")[:2]) + "/linux", "-Ithird_party/libxml/linux/include"]
    if src.startswith("third_party/libuv/"):
        args = [cc, "-std=gnu11", "-fPIC", "-Oz", "-ffunction-sections", "-fdata-sections",
                "-D_GNU_SOURCE", "-D_FILE_OFFSET_BITS=64", "-D_LARGEFILE_SOURCE",
                "-Ithird_party/libuv/include", "-Ithird_party/libuv/src", "-pthread"]
    args += ["-c", src]
    key = sha256(version + repr(args).encode()).hexdigest()
    dest = cache / (key + ".o")
    deps = dest.with_suffix(".json")
    if dest.exists() and deps.exists():
        previous = json.loads(deps.read_text())
        if src in previous and all((root / path).is_file() and digest(path) == value for path, value in previous.items()):
            return dest, "", True
    dep = dest.with_suffix(".d")
    temp = dest.with_suffix(".tmp")
    proc = sp.run([*args, "-MD", "-MF", "../" + str(dep), "-o", "../" + str(temp)],
                  cwd=root, capture_output=True, text=True, errors="replace")
    if proc.returncode:
        reason = next((s for s in proc.stderr.splitlines() if "error:" in s), str(proc.returncode))
        print("FAILED", src, reason[:320], flush=True)
        return None, shlex.join(args) + "\n" + proc.stderr, False
    paths = shlex.split(dep.read_text().replace("\\\n", " ").split(":", 1)[1])
    dep.unlink()
    # Discard the old descriptor first, so an interrupted cache write cannot
    # mark a new object valid for an old set of headers.
    deps.unlink(missing_ok=True)
    temp.replace(dest)
    deps.write_text(json.dumps({p: digest(p) for p in paths}, separators=(",", ":")))
    return dest, "", False


print(target, part, len(batch), Counter(units[s] for s in batch), flush=True)
errors, objects, reused = {}, [], 0
with ThreadPoolExecutor(max_workers=3) as pool:
    for i, (src, (obj, diagnostic, hit)) in enumerate(zip(batch, pool.map(compile_one, batch)), 1):
        if diagnostic:
            errors[src] = diagnostic
        else:
            reused += int(hit)
            if src == "../ci/elf-page.cpp":
                (output / "page.o").write_bytes(obj.read_bytes())
            else:
                objects.append(obj)
        if not i % 30 or i == len(batch):
            print(i, "/", len(batch), "failed", len(errors), "reused", reused, flush=True)
(output / f"errors{part}.json").write_text(json.dumps(errors, indent=2))
(output / f"part{part}.txt").write_text("".join(s + "\n" for s in batch if s not in errors))
sp.run(["ar", "rcs", output / f"kernel{part}.a", *objects], check=True)
if errors:
    raise SystemExit(f"{len(errors)} of {len(batch)} sources failed")
