#!/usr/bin/env bash
set -euo pipefail
revision=191f82c33fc0ff9ddaeedab90e6406a54a8e76c6
for name in mbvip/core/mb.h linux/windows.h; do
  curl --create-dirs -fsSL --retry 3 --max-time 60 -o "headers/$name" "https://raw.githubusercontent.com/weolar/miniblink132/$revision/$name"
done
flags=(-std=c++20 -Os -ffunction-sections -fdata-sections -Inet/include)
clang++ "${flags[@]}" -fms-extensions -DENABLE_MB=1 -Iheaders -Iheaders/linux -Wno-ignored-attributes -c linux/main.cpp -o cli.o
clang++ "${flags[@]}" -Wall -Wextra -static -fuse-ld=lld -Wl,--gc-sections linux/command.cpp \
  core/profile.cpp core/webdav.cpp core/site_files.cpp tests/command.cpp net/lib/lib{curl,ssl,crypto}.a -pthread -ldl -lm -o command-check
if readelf -d command-check | grep NEEDED; then exit 1; fi
python3 tests/command.py ./command-check --driver
clang++ -std=c++20 -Wall -Wextra -static -pthread -fuse-ld=lld tests/page_files.cpp -o page-files-check
(
  policy_test="$PWD/page-files-check"
  temp=$(mktemp -d)
  trap 'rm -rf -- "$temp"' EXIT
  cd "$temp"
  "$policy_test"
  [[ $(cat settings.mmb) == sample && $(cat output.bin) == sample && ! -e other.bin ]]
)
