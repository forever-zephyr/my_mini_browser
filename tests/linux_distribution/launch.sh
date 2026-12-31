#!/usr/bin/env bash
set -euo pipefail
work=$1
suite=$2
stage=$3
devices=(-nic none)
if [[ "$stage" == sync ]]; then
    devices=(-netdev tap,id=peer,ifname=mmbtap,script=no,downscript=no
        -device virtio-net-pci,netdev=peer
        -drive "if=virtio,format=raw,readonly=on,file=$4")
fi
timeout 360 qemu-system-x86_64 -enable-kvm -cpu host -smp 2 -m 2560 -nodefaults \
    -display none -serial stdio -no-reboot -kernel "$work/vmlinuz" -initrd "$work/initrd" \
    -drive "if=virtio,format=raw,file=$work/os.img" "${devices[@]}" \
    -append "root=/dev/vda rw console=ttyS0 quiet panic=-1 systemd.show_status=no mmb.stage=$stage" |
    tr -d '\r' | tee "$work/$stage.log"
grep -Fx "MMB distribution $suite $stage passed" "$work/$stage.log"
grep -Fx 'Guest test exit 0' "$work/$stage.log"
