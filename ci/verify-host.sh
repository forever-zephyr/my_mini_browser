#!/usr/bin/env bash
set -euo pipefail
chmod +x page-check
export MMB_FONT_DIR=/usr/share/fonts
timeout 90 ./page-check || {
  timeout -s INT -k 15 60 gdb -batch -ex run -ex 'thread apply all bt 18' ./page-check || true
  exit 1
}
if [[ "$TARGET" == linux ]]; then
  bash ci/cli-check.sh
else
  test "$TARGET" == android
  test -s app/MiniBrowser-dev.apk
  python3 tests/navigation.py ./page-check
fi
