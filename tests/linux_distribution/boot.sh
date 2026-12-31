#!/usr/bin/env bash
# Build the OS from signed distribution packages. Only the CLI and tests
# cross into the guest. Never mount a guest-modified disk on the runner.
set -euo pipefail
[[ "$GITHUB_ACTIONS" == true && "$RUNNER_ENVIRONMENT" == github-hosted && "$EUID" != 0 && -c /dev/kvm ]]
work=$(mktemp -d /var/tmp/mmb-system.XXXXXXXX)
# Allow the package download helper to traverse to its private lists directory.
sudo setfacl -m u:_apt:x "$work"
root="$work/root"
case "$SUITE" in
    noble)
        mirror=https://archive.ubuntu.com/ubuntu
        keys=ubuntu-archive-keyring
        kernel=linux-image-virtual ;;
    trixie)
        mirror=https://deb.debian.org/debian
        keys=debian-archive-keyring
        kernel=linux-image-amd64 ;;
    *) exit 1 ;;
esac
mmdebstrap --version
qemu-system-x86_64 --version
sudo mmdebstrap --mode=sudo --format=directory --variant=standard --architectures=amd64 \
    --keyring="/usr/share/keyrings/$keys.gpg" --aptopt='Acquire::Retries "3"' \
    --include="$kernel,systemd-sysv,initramfs-tools,python3,ca-certificates,openssl,apache2-bin,fonts-dejavu-core,iproute2" \
    "$SUITE" "$root" "$mirror"
sudo chroot "$root" dpkg-query -W 'linux-image-*' systemd libc6 python3 ca-certificates apache2-bin
sudo chroot "$root" useradd --create-home --user-group --uid 1000 reader
echo 'mmb-guest' | sudo tee "$root/etc/hostname"
printf '127.0.0.1 localhost mmb-guest reader.mmb.test\n::1 localhost\n' | sudo tee "$root/etc/hosts"
echo '/dev/vda / ext4 defaults 0 1' | sudo tee "$root/etc/fstab"
sudo install -Dm755 "$RUNNER_TEMP/mmb" "$root/usr/local/bin/mmb"
clang++ -std=c++20 -static -Os -pthread -Wall -Wextra -Werror tests/page_files.cpp -o "$work/policy"
sudo install -d "$root/opt/mmb"
sudo install -m755 "$work/policy" "$root/opt/mmb/"
sudo install -m644 tests/{command,documents,attachments,apache_dav,site_data}.py \
    tests/linux_distribution/{guest.sh,check.py,dav.py} "$root/opt/mmb/"
sudo install -m644 tests/linux_distribution/mmb-check.service "$root/etc/systemd/system/"
# The serial console is our only result channel. The generated getty can
# reset that TTY mid-test, even when no one is attempting a login.
sudo systemctl --root="$root" mask serial-getty@ttyS0.service
sudo systemctl --root="$root" enable mmb-check.service
sudo install -m644 "$root"/boot/vmlinuz-* "$work/vmlinuz"
sudo install -m644 "$root"/boot/initrd.img-* "$work/initrd"
sha256sum "$work/vmlinuz" "$work/initrd" "$RUNNER_TEMP/mmb"
truncate -s 5G "$work/os.img"
sudo mkfs.ext4 -q -F -d "$root" "$work/os.img"
for stage in write read sync; do
    # On hosted runners /dev/kvm may lose its ACL when the last VM exits.
    sudo setfacl -m "u:$(id -u):rw" /dev/kvm
    [[ -w /dev/kvm ]]
    if [[ "$stage" == sync ]]; then
        # A new namespace has no host network adapter or default route.
        # The server and VM run as the original runner user after setup.
        sudo unshare --net -- /bin/bash -eu -c '
            ip link set lo up
            ip tuntap add dev mmbtap mode tap user "$1"
            ip address add 192.0.2.1/30 dev mmbtap
            ip link set mmbtap up
            exec setpriv --reuid "$1" --regid "$2" --clear-groups --no-new-privs \
                env -i LANG=C.UTF-8 PATH=/usr/sbin:/usr/bin:/bin HOME="$3" \
                python3 -u tests/linux_distribution/peer.py "$3" "$4" "$5"
        ' peer "$(id -u)" "$(id -g)" "$work" "$SUITE" "$RUNNER_TEMP/mmb"
    else
        bash tests/linux_distribution/launch.sh "$work" "$SUITE" "$stage"
    fi
done
