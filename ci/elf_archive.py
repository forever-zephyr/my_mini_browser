"""Bundle only target runtime objects, without the bootstrap implementations."""
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory


standalone = {"mksnapshot.cc", "setup-isolate-deserialize.cc", "snapshot-external.cc", "v8-check.cpp"}
bootstrap = {"v8/src/init/setup-isolate-full.cc", "v8/src/snapshot/snapshot-empty.cc",
             "v8/src/snapshot/embedded/embedded-empty.cc"}
seen = set()
members = {}

with TemporaryDirectory() as work:
    for i in range(12):
        archive = Path(f"part{i}.a").resolve()
        sources = archive.with_suffix(".txt").read_text().splitlines()
        if seen.intersection(sources) or len(set(sources)) != len(sources):
            raise ValueError(f"Duplicate sources in part {i}")
        seen.update(sources)
        paths = [p for p in sources if Path(p).name not in standalone]
        objects = sp.check_output(["ar", "t", archive], text=True).splitlines()
        if len(paths) != len(objects) or any(not re.fullmatch(r"[a-f0-9]{64}\.o", obj) for obj in objects):
            raise ValueError(f"Unexpected archive members in part {i}")
        sp.run(["ar", "x", archive], check=True, cwd=work)
        for src, obj in zip(paths, objects, strict=True):
            if src not in bootstrap:
                members[Path(work) / obj] = src
    if not bootstrap.issubset(seen) or len(members) != len(seen) - len(standalone) - len(bootstrap):
        raise ValueError("Missing, duplicate or unexpected bootstrap objects")
    members.update({Path("setup-isolate-deserialize.o"): "v8/src/init/setup-isolate-deserialize.cc",
                    Path("snapshot-external.o"): "v8/src/snapshot/snapshot-external.cc",
                    Path("embedded.o"): "embedded.S", Path("data.o"): "icudtl.dat + snapshot_blob.bin"})
    # Batch arguments to avoid exceeding the runner's exec argument limit.
    files = list(members)
    for offset in range(0, len(files), 300):
        sp.run(["ar", "rcSD", "libminiv8.a", *files[offset:offset+300]], check=True)
    sp.run(["ar", "sD", "libminiv8.a"], check=True)
    Path("members.tsv").write_text("".join(f"{p.name}\t{src}\n" for p, src in members.items()))
    print("Source-built runtime archive:", len(members), "members.", flush=True)
