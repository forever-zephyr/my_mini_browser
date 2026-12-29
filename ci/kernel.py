"""Compile the remaining MiniBlink 132 Windows x64 code for direct static linkage."""
from pathlib import Path
import sys
from build132 import archive, inputs, project, root
from embed132 import prepare_renderer

index = int(sys.argv[1])
parts = 20
if not 0 <= index < parts:
    raise ValueError("Invalid kernel shard")
prepare_renderer(root)
# The original has an intentional invalid write in place of Abseil's handler.
# Use throw_delegate.cc from the V8 build and keep the rest of the parser.
parser = root / "third_party/liburlpattern/url_parse.cc"
data = parser.read_bytes().replace(b"\r\n", b"\n")
stub = b"void absl::base_internal::ThrowStdOutOfRange(char const*)\n{\n    *(int*)1 = 1;\n}"
if data.count(stub) != 1:
    raise ValueError("Unexpected Abseil fallback")
parser.write_bytes(data.replace(stub, b""))

built = {p for _, p in inputs()}
units = {}
for name in ("miniblink108/mb_platform", "miniblink108/miniblink108", "chromium/chromium",
             "miniblink108/gen_1", "harfbuzz/harfbuzz", "skia/skia", "util/util",
             "v8/v8_gin", "openssl/openssl", "maindll/maindll"):
    for path in project(name)[1]:
        if path in built or path.name == "raw_logging_empty.cc":
            continue
        if path.parent == Path("content/resources"):
            if (root / path).exists():
                raise ValueError(f"Unexpected upstream resource: {path}")
            continue
        if path.suffix.lower() not in {".cc", ".c", ".cpp", ".cxx"} or not (root / path).is_file():
            raise ValueError(f"Unexpected input: {path}")
        units.setdefault(path, name)
print("Additional translation units:", len(units))
batch = [(name, path) for path, name in units.items()][index::parts]
# Both implementations define LayoutTheme::NativeTheme. This target is Windows.
batch = [item for item in batch if item[1].name != "layout_theme_android.cc"]
# Additional definitions referenced by the static consumer but absent from
# the vendor's DLL manifests. Keep them together for incremental rebuilds.
if index == 2:
    for source in ("skottie/src/SlotManager.cpp", "skresources/src/SkAnimCodecPlayer.cpp",
                   "skshaper/src/SkShaper.cpp", "skshaper/src/SkShaper_factory.cpp",
                   "skshaper/src/SkShaper_primitive.cpp"):
        batch.append(("skia/skia", Path("third_party/skia/modules") / source))
archive("kernel", index, batch)
