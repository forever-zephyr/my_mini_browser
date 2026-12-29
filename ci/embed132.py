"""Embed only resources produced by the ICU and V8 source jobs (Windows x64)."""
from pathlib import Path
import subprocess

resources = {"icudtlData": "icudtl.dat", "SnapshotBlobBinX64": "snapshot_blob.bin"}


def embed(directory):
    assembly = ['.section .rdata,"dr"']
    for symbol, filename in resources.items():
        size = (directory / filename).stat().st_size
        if not 1024 <= size <= 0x7FFFFFFF:
            raise ValueError(f"Unexpected size of {filename}: {size}")
        assembly.extend([".balign 16", f".globl {symbol}", f"{symbol}:", f'.incbin "{filename}"',
                         ".balign 4", f".globl {symbol}Size", f"{symbol}Size:", f".long {size}"])
    (directory / "resources.s").write_text("\n".join(assembly) + "\n", encoding="ascii")
    subprocess.run(["clang", "-c", "resources.s", "-o", "resources.obj"], cwd=directory, check=True)


def prepare_renderer(root):
    # Keep upstream's source encoding and use the actual blob length at run time.
    renderer = root / "content/renderer/RenderThreadImpl.cpp"
    data = renderer.read_bytes()
    for old, new in [
        (b"extern unsigned char icudtlData[1884304];", b'extern "C" const unsigned char icudtlData[];'),
        (b"extern unsigned char SnapshotBlobBinX64[327326];",
         b'extern "C" const unsigned char SnapshotBlobBinX64[];\nextern "C" const int SnapshotBlobBinX64Size;'),
        (b"sizeof(SnapshotBlobBinX64)", b"SnapshotBlobBinX64Size"),
    ]:
        if data.count(old) != 1:
            raise ValueError(f"Unexpected renderer declaration: {old}")
        data = data.replace(old, new)
    renderer.write_bytes(data)
