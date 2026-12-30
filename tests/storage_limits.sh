#!/usr/bin/env bash
set -euo pipefail
# Constrain only the disposable profile, never the runner's own filesystem.
[[ "${GITHUB_ACTIONS:-}" == true && "$EUID" != 0 ]]
root=$(mktemp -d)
trap 'rmdir "$root"' EXIT
sudo unshare --mount --propagation private -- /bin/sh -eu -c '
    mount -t tmpfs -o size=64M,mode=0700,uid="$2",gid="$3",nosuid,nodev,noexec tmpfs "$1"
    exec setpriv --reuid "$2" --regid "$3" --clear-groups --no-new-privs \
        python3 tests/storage_limits.py "$4" "$1"
' limits "$root" "$(id -u)" "$(id -g)" "$1"
