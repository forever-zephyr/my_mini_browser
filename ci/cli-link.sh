#!/usr/bin/env bash
set -euo pipefail
bash ci/cli-input.sh
clang++ -static -std=c++20 -Oz -ffunction-sections -fdata-sections -fuse-ld=lld \
  -Wl,--gc-sections,--error-limit=0,-z,noexecstack -Inet/include cli.o \
  linux/command.cpp core/profile.cpp core/webdav.cpp core/site_files.cpp -Wl,--start-group kernel*.a \
  libminiv8.a fonts/linux/libfreetype.a net/lib/lib{curl,ssl,crypto}.a -Wl,--end-group \
  -latomic -pthread -ldl -lm -o mmb
nm -n --defined-only mmb | awk '$2 ~ /^[TtWw]$/' > linux-symbols.txt
strip --strip-unneeded mmb
if readelf -d mmb | grep NEEDED; then exit 1; fi
if readelf -lW mmb | grep INTERP; then exit 1; fi
wc -c mmb
