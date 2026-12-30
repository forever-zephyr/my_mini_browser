#!/usr/bin/env bash
# All boot media are temporary. The VM receives no host directory, credentials,
# external network adapter or block device.
set -euo pipefail
[[ "$GITHUB_ACTIONS" == true && "$EUID" != 0 && -w /dev/kvm ]]
work=$(mktemp -d "$RUNNER_TEMP/mmb-guest.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
case "$SUITE" in
  focal|jammy|mantic|noble)
    mirror=https://archive.ubuntu.com/ubuntu
    if [[ "$SUITE" == mantic ]]; then mirror=https://old-releases.ubuntu.com/ubuntu; fi
    keys=ubuntu-archive-keyring
    meta=linux-image-generic ;;
  bookworm|trixie)
    mirror=https://deb.debian.org/debian
    keys=debian-archive-keyring
    meta=linux-image-amd64 ;;
  *) exit 1 ;;
esac
# Use a private APT index and distribution signatures. Never install the guest
# kernel or add its archive to the runner's system sources.
(
  cd "$work"
  mkdir -p lists/partial
  touch status
  echo "deb [arch=amd64 signed-by=/usr/share/keyrings/$keys.gpg] $mirror $SUITE main" > guest.list
  opts=(-o Dir::Etc::sourcelist="$work/guest.list" -o Dir::Etc::sourceparts=-
        -o Dir::State::status="$work/status"
        -o Dir::State::lists="$work/lists" -o Dir::Cache::pkgcache="" -o Dir::Cache::srcpkgcache=""
        -o Acquire::Languages=none -o Acquire::Retries=3 -o APT::Update::Error-Mode=any)
  apt-get "${opts[@]}" update
  package=$(apt-cache "${opts[@]}" depends "$meta" | awk '$1=="Depends:" && $2~/^linux-image-[0-9]/{print $2}')
  [[ "$package" == linux-image-"$SERIES".* && "$package" != *$'\n'* ]]
  apt-get "${opts[@]}" download "$package"
  dpkg-deb -f ./*.deb Package Version Source
  sha256sum ./*.deb
  dpkg-deb -x ./*.deb image
  mv image/boot/vmlinuz-* vmlinuz
  sha256sum vmlinuz
)
root="$work/root"
mkdir -p "$root"/{proc,dev,sys,tmp,work,etc,tests,usr/share/fonts,usr/bin}
cc -std=c11 -static -Os -Wall -Wextra -Werror tests/linux_guest/init.c -o "$root/init"
clang++ -std=c++20 -static -Os -pthread -Wall -Wextra -Werror tests/page_files.cpp -o "$root/policy"
install -m755 "$RUNNER_TEMP/mmb" "$root/mmb"
cp tests/{command,documents,site_data}.py tests/linux_guest/check.py "$root/tests/"
cp /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf "$root/usr/share/fonts/"
printf '127.0.0.1 localhost\n::1 localhost\n' > "$root/etc/hosts"
echo 'hosts: files' > "$root/etc/nsswitch.conf"
printf '%s %s\n' "$SERIES" "$EXPECTED" > "$root/expected"
# Only the test driver needs Python and its shared libraries. The CLI and
# the independent file-policy test are both statically linked.
python=$(readlink -f /usr/bin/python3)
stdlib=$("$python" -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')
install -m755 "$python" "$root/usr/bin/python3"
cp -a --parents "$stdlib" "$root"
find "$root/usr/lib" -type d -name __pycache__ -prune -exec rm -rf {} +
{ ldd "$python"; find "$stdlib/lib-dynload" -name '*.so' -exec ldd {} \; ; } |
  awk '$2=="=>" && $3~/^\// {print $3} $1~/^\// {print $1}' | sort -u |
  xargs -r cp -L --parents -t "$root"
(cd "$root" && find . -print0 | cpio -o --null --format=newc --owner=0:0 | gzip -1) > "$work/initrd"
lsm=landlock
if [[ "$EXPECTED" == disabled ]]; then lsm=capability; fi
qemu-system-x86_64 --version
timeout 300 qemu-system-x86_64 -enable-kvm -cpu host -smp 2 -m 2048 -nodefaults \
  -display none -serial stdio -no-reboot -nic none -kernel "$work/vmlinuz" -initrd "$work/initrd" \
  -append "console=ttyS0 quiet panic=-1 lsm=$lsm random.trust_cpu=on rdinit=/init" |
  tr -d '\r' | tee "$work/console"
grep -Fx 'MMB guest verification passed' "$work/console"
