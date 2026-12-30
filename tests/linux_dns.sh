#!/usr/bin/env bash
set -euo pipefail
# Only the disposable Actions VM sets up these private namespaces. No change
# to the host resolver, interfaces or privileged port policy is needed.
[[ "${GITHUB_ACTIONS:-}" == true && "$EUID" != 0 ]]
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
printf 'nameserver 127.0.0.1\noptions timeout:1 attempts:1\n' > "$temp/resolv.conf"
printf 'hosts: files dns\n' > "$temp/nsswitch.conf"
sudo unshare --mount --net --propagation private -- /bin/sh -eu -c '
    ip link set lo up
    sysctl -q -w net.ipv4.ip_unprivileged_port_start=53
    mount --bind "$1/resolv.conf" /etc/resolv.conf
    mount --bind "$1/nsswitch.conf" /etc/nsswitch.conf
    exec setpriv --reuid "$2" --regid "$3" --clear-groups --no-new-privs \
        python3 tests/linux_dns.py "$4" "$5"
' dns "$temp" "$(id -u)" "$(id -g)" "$1" "${2:-default}"
