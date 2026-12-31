"""Compile the remaining MiniBlink 132 Windows x64 code for direct static linkage."""
from pathlib import Path
import re
import sys
from build132 import archive, inputs, project, root
from embed132 import prepare_renderer
from tls_defaults import secure_sources
from view_defaults import prepare_browser_sources, restrict_defaults
from windows_kernel_network import prepare
from windows_menu import prepare_menu
from windows_keyboard import prepare_keyboard
from site_data import prepare_keys
from cookie_adapter import prepare_context

index = int(sys.argv[1])
parts = 20
if not 0 <= index < parts:
    raise ValueError("Invalid kernel shard")
network = prepare(root)
prepare_renderer(root)
restrict_defaults(root)
# Match bridge.py. Remove the source BOM before adding any C++ declarations.
secure_sources(root, windows=True)
prepare_keyboard(root)
prepare_browser_sources(root)
prepare_menu(root)
prepare_keys(root)
prepare_context(root)

built = {p for _, p in inputs()}
units = {}
for name in ("miniblink108/mb_platform", "miniblink108/miniblink108", "chromium/chromium",
             "miniblink108/gen_1", "harfbuzz/harfbuzz", "skia/skia", "util/util",
             "v8/v8_gin", "maindll/maindll"):
    for path in project(name)[1]:
        if path in built or path.name == "raw_logging_empty.cc" or path.parts[:2] in {
                ("third_party", "libcurl"), ("third_party", "openssl")}:
            continue
        if path.parent == Path("content/resources"):
            if (root / path).exists():
                raise ValueError(f"Unexpected upstream resource: {path}")
            continue
        if path.suffix.lower() not in {".cc", ".c", ".cpp", ".cxx"} or not (root / path).is_file():
            raise ValueError(f"Unexpected input: {path}")
        units.setdefault(path, name)
print("Additional translation units:", len(units))
view_part = list(units).index(Path("content/browser/MbWebview.cpp")) % parts
print("View defaults compiled in kernel shard", view_part, flush=True)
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
(Path("out") / f"kernel{index}.network").write_text(network + "\n")
if index == view_part:
    (Path("out") / f"kernel{index}.defaults").write_text("restricted-v1\n")
