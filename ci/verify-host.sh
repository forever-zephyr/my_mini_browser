#!/usr/bin/env bash
set -euo pipefail
chmod +x page-check
export MMB_FONT_DIR=/usr/share/fonts
timeout 90 ./page-check || {
  timeout -s INT -k 15 60 gdb -batch -ex run -ex 'thread apply all bt 18' ./page-check || true
  exit 1
}
python3 tests/attachments.py ./page-check
timeout 30 ./page-check --tabs
timeout -k 3 25 ./page-check --pipe-wait
if [[ "$TARGET" == linux ]]; then
  bash ci/cli-check.sh
else
  test "$TARGET" == android
  test -s app/MiniBrowser-dev.apk
  timeout 60 ./page-check --tab-cycles
  python3 tests/navigation.py ./page-check
  MMB_CHECK_INPUT=1 timeout 35 ./page-check --edit
  timeout 35 ./page-check --scroll
  timeout 35 ./page-check --pinch
fi
