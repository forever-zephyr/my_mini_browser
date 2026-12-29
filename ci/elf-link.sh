#!/usr/bin/env bash
set -euo pipefail
cd combined
cc=clang
arch="Advanced Micro Devices X86-64"
runtime=(-latomic)
if [[ "$TARGET" == android ]]; then
  cc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android26-clang"
  arch=AArch64
  runtime=()
fi
archives=()
for i in {0..11}; do
  test -s "part$i.a"
  archives+=("part$i.a")
done
if [[ "$1" == bootstrap ]]; then
  app=mksnapshot
  inputs=(mksnapshot.o)
else
  app=v8-check
  sha256sum -c SHA256SUMS
  "$cc" -c embedded.S -o embedded.o
  cat > data.s <<'ASM'
.section .rodata
.balign 16
.global icudtlData
icudtlData:
.incbin "icudtl.dat"
.balign 16
.global MiniV8Snapshot
.global SnapshotBlobBinX64
MiniV8Snapshot:
SnapshotBlobBinX64:
.incbin "snapshot_blob.bin"
MiniV8SnapshotEnd:
.balign 4
.global MiniV8SnapshotSize
.global SnapshotBlobBinX64Size
MiniV8SnapshotSize:
SnapshotBlobBinX64Size:
.long MiniV8SnapshotEnd - MiniV8Snapshot
ASM
  "$cc" -c data.s -o data.o
  python3 ../ci/elf_archive.py
  inputs=(v8-check.o)
  archives=(libminiv8.a)
  sha256sum libminiv8.a members.tsv | tee runtime.sha256
fi
"${cc}++" -static -fuse-ld=lld -Wl,--gc-sections,--error-limit=50,-z,noexecstack -o "$app" "${inputs[@]}" -Wl,--start-group "${archives[@]}" -Wl,--end-group "${runtime[@]}" -pthread -ldl -lm
readelf -h "$app" | grep -F "$arch"
if readelf -d "$app" | grep NEEDED; then exit 1; fi
wc -c "$app"
