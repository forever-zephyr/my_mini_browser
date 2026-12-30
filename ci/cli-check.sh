#!/usr/bin/env bash
set -euo pipefail
chmod +x mmb
verify_cli() {
  python3 tests/command.py ./mmb
  python3 tests/navigation.py ./mmb
  python3 tests/documents.py ./mmb
  python3 tests/viewport.py ./mmb
  python3 tests/attachments.py ./mmb
  python3 tests/linux_worker.py ./mmb
  python3 tests/linux_network.py ./mmb
  bash tests/linux_dns.sh ./mmb
}
verify_cli
if (( $(stat -c %s mmb) > 20*1024*1024 )); then
  url=https://github.com/upx/upx/releases/download/v5.3.1/upx-5.3.1-amd64_linux.tar.xz
  curl -fsSL --retry 3 --max-time 90 -o upx.tar.xz "$url"
  echo 'a559745c9de96101f77cab4a71c396556181b748fcade73e51cc5a6268dcecad  upx.tar.xz' | sha256sum -c -
  tar -xf upx.tar.xz
  upx=./upx-5.3.1-amd64_linux/upx
  "$upx" -5 mmb
  "$upx" -t mmb
  verify_cli
fi
wc -c mmb
