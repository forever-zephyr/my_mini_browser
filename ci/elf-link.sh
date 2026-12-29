#!/usr/bin/env bash
set -euo pipefail
cd combined
cc=clang
arch="Advanced Micro Devices X86-64"
if [[ "$TARGET" == android ]]; then
  cc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android26-clang"
  arch=AArch64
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
.global SnapshotBlobBinX64
SnapshotBlobBinX64:
.incbin "snapshot_blob.bin"
.global SnapshotBlobBinX64Size
SnapshotBlobBinX64Size:
.long . - SnapshotBlobBinX64
ASM
  "$cc" -c data.s -o data.o
  inputs=(v8-check.o setup-isolate-deserialize.o snapshot-external.o embedded.o data.o)
fi
"${cc}++" -static -fuse-ld=lld -Wl,--gc-sections,--error-limit=50,-z,noexecstack -o "$app" "${inputs[@]}" -Wl,--start-group "${archives[@]}" -Wl,--end-group -pthread -ldl -lm
readelf -h "$app" | grep -F "$arch"
if readelf -d "$app" | grep NEEDED; then exit 1; fi
wc -c "$app"
