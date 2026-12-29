#!/usr/bin/env bash
set -euo pipefail
sha256sum -c runtime.sha256
(cd fonts && sha256sum -c SHA256SUMS)
python3 - <<'PY' | tee failures.txt
from pathlib import Path
import json
repaired = set(Path("compiled/part20.txt").read_text().splitlines()) if Path("compiled/part20.txt").exists() else set()
for i in range(20):
    for src, text in json.loads(Path(f"errors{i}.json").read_text()).items():
        if src in repaired:
            continue
        print(src, next((s for s in text.splitlines() if "error:" in s), "compiler failure"))
PY
cc=clang++
runtime=(-latomic)
if [[ "$TARGET" == android ]]; then
  cc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android26-clang++"
  runtime=()
fi
for i in {0..19}; do test -s "kernel$i.a"; done
"$cc" -static -fuse-ld=lld -Wl,--gc-sections,--error-limit=0,-z,noexecstack -o page-check page.o \
  -Wl,--start-group kernel*.a libminiv8.a "fonts/$TARGET/libfreetype.a" net/lib/lib{curl,ssl,crypto}.a -Wl,--end-group \
  "${runtime[@]}" -pthread -ldl -lm 2>&1 | tee link.log
test ! -s failures.txt
if readelf -d page-check | grep NEEDED; then exit 1; fi
