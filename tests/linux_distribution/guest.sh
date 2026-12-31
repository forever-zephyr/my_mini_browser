#!/usr/bin/env bash
# Installed in a disposable guest. No certificate is added to the host.
set -euo pipefail
[[ "$(cat /proc/1/comm)" == systemd && "$(findmnt -no SOURCE /)" == /dev/vda ]]
finish() {
    status=$?
    printf '\nGuest test exit %s\n' "$status"
    sync
    systemctl --no-block poweroff
}
trap finish EXIT
source /etc/os-release
stage=$(sed -n 's/.*mmb.stage=\([a-z]*\).*/\1/p' /proc/cmdline)
echo "Guest $PRETTY_NAME $(uname -r) stage=$stage"
cat /proc/cmdline
ip -br address
sha256sum /usr/local/bin/mmb
check() {
    runuser -u reader -- env -i HOME=/home/reader PATH=/usr/local/bin:/usr/bin:/bin \
        LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 python3 -u "/opt/mmb/${2:-check}.py" "$1"
}
case "$stage" in
    write)
        cat /proc/sys/kernel/random/boot_id > first-boot
        openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=Guest-Root \
            -addext basicConstraints=critical,CA:TRUE -addext keyUsage=critical,keyCertSign,cRLSign \
            -out guest.crt -keyout ca.key 2>keygen.log
        openssl req -newkey rsa:2048 -nodes -subj /CN=reader.mmb.test \
            -keyout page.key -out page.csr 2>>keygen.log
        printf 'basicConstraints=critical,CA:FALSE\nsubjectAltName=DNS:reader.mmb.test\nextendedKeyUsage=serverAuth\n' > extensions
        openssl x509 -req -in page.csr -CA guest.crt -CAkey ca.key -set_serial 17 \
            -extfile extensions -days 1 -out page.crt
        chgrp reader page.key
        chmod 640 page.key
        check untrusted
        install -m644 guest.crt /usr/local/share/ca-certificates/mmb-guest.crt
        update-ca-certificates
        check write ;;
    read)
        first=$(cat first-boot)
        current=$(cat /proc/sys/kernel/random/boot_id)
        [[ -n "$first" && -n "$current" && "$first" != "$current" ]]
        check read
        unlink /usr/local/share/ca-certificates/mmb-guest.crt
        update-ca-certificates --fresh
        check untrusted ;;
    sync)
        udevadm settle
        # Only one NIC. Keep the link local and do not configure DNS.
        iface=$(ls /sys/class/net | grep -vx lo)
        ip address add 192.0.2.2/30 dev "$iface"
        ip link set "$iface" up
        [[ -z "$(ip route show default)" ]]
        mount -o ro,nosuid,nodev,noexec /dev/vdb /mnt
        check private dav
        install -m644 /mnt/dav.crt /usr/local/share/ca-certificates/mmb-dav.crt
        update-ca-certificates
        check system dav ;;
    *) exit 1 ;;
esac
printf '\nMMB distribution %s %s passed\n' "$VERSION_CODENAME" "$stage"
