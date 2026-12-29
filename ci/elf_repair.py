"""Recompile only failed, new or explicitly edited units from a known source run."""
from pathlib import Path
import json
import subprocess as sp


def select(units, changed):
    checked = set()
    rebuild = set(changed)
    for i in range(20):
        sources = Path(f"part{i}.txt").read_text().splitlines()
        failed = json.loads(Path(f"errors{i}.json").read_text())
        if set(sources).intersection(failed) or checked.intersection([*sources, *failed]):
            raise ValueError(f"Unexpected duplicate unit in group {i}")
        checked.update(sources)
        checked.update(failed)
        rebuild.update(failed)
        archive = f"kernel{i}.a"
        objects = sp.check_output(["ar", "t", archive], text=True).splitlines()
        sources = [s for s in sources if s != "../ci/elf-page.cpp"]
        remove = [obj for name, obj in zip(sources, objects, strict=True) if name in changed]
        if remove:
            sp.run(["ar", "d", archive, *remove], check=True)
    if not checked.issubset(units) or not rebuild.issubset(units):
        raise ValueError("Archive source inventory changed, dispatch a fresh build")
    return sorted(rebuild | (set(units) - checked))
