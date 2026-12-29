"""Bootstrap mksnapshot using MiniBlink's V8 sources and generated C++, never its code blobs."""
from pathlib import Path
import sys
from build132 import archive, compile_file, inputs, out

parts = 12
index = int(sys.argv[1])
if not 0 <= index < parts:
    raise ValueError("invalid shard")
all_inputs = list(dict.fromkeys(inputs()))
# Filter the language server after partitioning to preserve cache locality.
units = [unit for unit in all_inputs[index::parts] if unit[1].name not in {"torque-language-server.cc", "mksnapshot.cc"}]
archive("part", index, units)

# Keep executable entry points and the alternative runtime objects outside
# archive selection. Each is emitted once, alongside its assigned shard.
extras = [
    Path("v8/src/snapshot/mksnapshot.cc"),
    Path("v8/src/init/setup-isolate-deserialize.cc"),
    Path("v8/src/snapshot/snapshot-external.cc"),
    Path("ci/v8-check.cpp").resolve(),
    Path("windows/v8-memory.cpp").resolve(),
]
if index < len(extras):
    import shutil
    src = extras[index]
    obj = compile_file(("v8/v8_2", src))
    if obj is None:
        raise SystemExit("Could not compile " + str(src))
    shutil.copyfile(obj, out / (src.stem + ".obj"))
