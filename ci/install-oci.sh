#!/usr/bin/env bash
# CI tooling only. Binaries do not enter the MiniBlink link or the archive.
set -euo pipefail
tools="$RUNNER_TEMP/mmb-oci"
mkdir -p "$tools"
cd "$tools"
fetch_tool() {
  curl -fsSL --retry 3 --retry-all-errors --max-time 120 -o "$1" "$2"
  echo "$3  $1" | sha256sum -c -
}
case "$RUNNER_OS" in
  Linux)
    fetch_tool oras.tar.gz https://github.com/oras-project/oras/releases/download/v1.5.0/oras_1.5.0_linux_amd64.tar.gz \
      a3f9600ede822fa0eacc1160cb27243c1253f62cf2ddada7bebe203c551e6bb6
    tar -xzf oras.tar.gz oras
    if [[ "$1" == test ]]; then
      fetch_tool registry.tar.gz https://github.com/distribution/distribution/releases/download/v3.1.5/registry_3.1.5_linux_amd64.tar.gz \
        7f3a513972b879e16d3dda6f95699b71504c953f27516894c76c025472c1808b
      tar -xzf registry.tar.gz registry
    fi
    pwd >> "$GITHUB_PATH"
    ;;
  Windows)
    fetch_tool oras.zip https://github.com/oras-project/oras/releases/download/v1.5.0/oras_1.5.0_windows_amd64.zip \
      251dd31946534b14b771f965ec96ebe6547e8e07d85a232754ce3ff9e966a643
    python -c 'from zipfile import ZipFile; ZipFile("oras.zip").extract("oras.exe")'
    python -c 'import os; print(os.getcwd())' >> "$GITHUB_PATH"
    ;;
  *) exit 1 ;;
esac
./oras version
