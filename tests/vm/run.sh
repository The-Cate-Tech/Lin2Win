#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Boot a distro's own cloud image, install Lin2Win's package in it, plug in an emulated USB
# stick, write it with the real udisks2 (guest.py), then boot a UEFI PC from the result (D18).
#
#   tests/vm/run.sh NAME IMAGE_URL rpm|deb|arch|flatpak DIST_FOLDER IMAGES_FOLDER
#
# Needs: qemu-system-x86, qemu-utils, cloud-image-utils, ovmf, ssh, curl. Fast only with /dev/kvm.
set -euo pipefail
name="$1" url="$2" kind="$3"
dist="$(cd "$4" && pwd)" images="$(cd "$5" && pwd)"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
w="$(mktemp -d -p "${VM_TMP:-/tmp}" "l2w-$name.XXXXXX")"
port=$((20000 + RANDOM % 20000))
accel=(-accel tcg -cpu max)
[ -w /dev/kvm ] && accel=(-accel kvm -cpu host)
trap 'kill "$(cat "$w/pid" 2>/dev/null)" 2>/dev/null || true; rm -rf "$w"' EXIT

curl -fsSL --retry 3 -o "$w/base.qcow2" "$url"
qemu-img create -q -f qcow2 -b base.qcow2 -F qcow2 "$w/disk.qcow2" 24G
truncate -s 16G "$w/stick.img"
truncate -s 2G "$w/small.img"
ssh-keygen -q -t ed25519 -N '' -f "$w/key"
cat > "$w/user-data" <<CLOUD
#cloud-config
users:
  - name: tech
    groups: [wheel, sudo]
    sudo: "ALL=(ALL) NOPASSWD:ALL"
    shell: /bin/bash
    ssh_authorized_keys: ["$(cat "$w/key.pub")"]
CLOUD
printf 'instance-id: l2w\nlocal-hostname: l2w\n' > "$w/meta-data"
cloud-localds "$w/seed.iso" "$w/user-data" "$w/meta-data"

qemu-system-x86_64 "${accel[@]}" -machine q35 -smp 2 -m 3072 -display none -daemonize -pidfile "$w/pid" \
    -serial "file:$w/serial.log" \
    -drive "file=$w/disk.qcow2,if=virtio" \
    -drive "file=$w/seed.iso,if=ide,media=cdrom,readonly=on" \
    -device qemu-xhci \
    -drive "id=s1,if=none,format=raw,file=$w/stick.img" -device usb-storage,drive=s1,serial=L2WSTICK,removable=on \
    -drive "id=s2,if=none,format=raw,file=$w/small.img" -device usb-storage,drive=s2,serial=L2WSMALL,removable=on \
    -virtfs "local,path=$dist,mount_tag=dist,security_model=none,readonly=on" \
    -drive "file=$images/windows.iso,if=virtio,format=raw,readonly=on" \
    -drive "file=$images/linux.iso,if=virtio,format=raw,readonly=on" \
    -netdev "user,id=n,hostfwd=tcp:127.0.0.1:$port-:22" -device virtio-net-pci,netdev=n

vm() { ssh -q -i "$w/key" -p "$port" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
           -o ConnectTimeout=5 -o ServerAliveInterval=15 tech@127.0.0.1 "$@"; }
put() { scp -q -i "$w/key" -P "$port" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "$@"; }
up=""
for _ in $(seq 1 120); do if vm true 2>/dev/null; then up=1; break; fi; sleep 5; done
[ -n "$up" ] || { echo "the VM didn't come up"; tail -40 "$w/serial.log"; exit 1; }
vm 'sudo cloud-init status --wait >/dev/null 2>&1; . /etc/os-release; echo "== $PRETTY_NAME, kernel $(uname -r), SELinux $(getenforce 2>/dev/null || echo none)"'

v="$(basename "$dist"/lin2win-*-x86_64.tar.gz -x86_64.tar.gz)"
v="${v#lin2win-}"
py=/opt/lin2win/usr/python/bin/python3
case "$kind" in
    rpm) put "$dist/phosphor-lin2win-$v-1.x86_64.rpm" tech@127.0.0.1:l2w.rpm
         vm 'sudo dnf install -y -q ./l2w.rpm' ;;
    deb) put "$dist/lin2win_${v}_amd64.deb" tech@127.0.0.1:l2w.deb
         vm 'sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ./l2w.deb kbd >/dev/null' ;;
    flatpak) put "$dist"/Lin2Win-*.flatpak tech@127.0.0.1:l2w.flatpak
         vm 'sudo dnf install -y -q flatpak udisks2 dosfstools && flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo && flatpak install --user -y --noninteractive ./l2w.flatpak | tail -2' ;;
    arch) put "$dist/lin2win-$v-x86_64.tar.gz" "$dist/PKGBUILD" tech@127.0.0.1:
          vm 'sudo pacman -Syu --noconfirm --needed -q base-devel >/dev/null 2>&1; makepkg -si --noconfirm 2>&1 | tail -3'
          # A new kernel came with that; until a restart its modules can't load.
          vm 'sudo reboot' || true
          sleep 15; for _ in $(seq 1 60); do vm true 2>/dev/null && break; sleep 3; done ;;
esac
put "$here/guest.py" tech@127.0.0.1:
vm 'rpm -q udisks2 2>/dev/null || dpkg -s udisks2 2>/dev/null | grep ^Version || pacman -Q udisks2'
# Raw writes, and opening an ISO from udisks2 2.12 on, need a password on a desktop. Nobody can
# type one here, so this VM answers yes to those two questions, and only those; everything else runs under the distro's own policy.
# First, without it, the message has to be a clear one.
vm 'mkdir -p img && sudo sh -c "ln -sf /dev/vdb /tmp/w; ln -sf /dev/vdc /tmp/l" && sudo cat /dev/vdb > img/windows.iso && sudo cat /dev/vdc > img/linux.iso && ls -la img'

# Log in the way a person does: a session on the seat, which polkit treats as "active".
cat > "$w/seat.service" <<UNIT
[Unit]
After=systemd-user-sessions.service
Conflicts=getty@tty7.service
[Service]
Type=oneshot
User=tech
PAMName=login
TTYPath=/dev/tty7
TTYReset=yes
StandardInput=tty-force
StandardOutput=append:/tmp/guest.log
StandardError=append:/tmp/guest.log
WorkingDirectory=/home/tech
TimeoutStartSec=infinity
Environment=QT_QPA_PLATFORM=offscreen XDG_SESSION_TYPE=wayland XDG_SESSION_CLASS=user
ExecStart=/bin/sh /home/tech/seat.sh
UNIT
put "$w/seat.service" tech@127.0.0.1:l2w-seat.service
vm 'sudo install -m644 l2w-seat.service /etc/systemd/system/ && { sudo restorecon /etc/systemd/system/l2w-seat.service 2>/dev/null || true; } && sudo systemctl daemon-reload'
seat() {  # seat COMMAND: run it in that session and show what it said
    # shellcheck disable=SC2016  # expanded in the VM
    printf '%s\n' 'for i in 1 2 3 4 5 6 7 8 9 10; do [ "$(loginctl show-session "$XDG_SESSION_ID" -p Active --value)" = yes ] && break; sleep 0.5; done' \
        'loginctl show-session "$XDG_SESSION_ID" -p Active -p Seat' "$1" > "$w/seat.sh"
    put "$w/seat.sh" tech@127.0.0.1:
    vm 'sudo rm -f /tmp/guest.log; sudo chvt 7 2>/dev/null; sudo systemctl start l2w-seat 2>/dev/null; r=$?; sudo cat /tmp/guest.log; exit $r'
}
cli="/usr/bin/lin2win"
[ "$kind" = flatpak ] && cli="setpriv --inh-caps=-all --ambient-caps=-all flatpak run io.github.the_cate_tech.Lin2Win"
dev='"/dev/$(lsblk -dno NAME,SERIAL | awk "/L2WSTICK/ {print \$1}")"'
echo "== a raw write with nobody to ask for a password"
if seat "$cli write /home/tech/img/linux.iso --drive $dev --yes-erase-this-drive"; then
    echo "NOTE  this distro let an active user write a stick without a password"
else
    vm 'sudo grep -q -E "polkit agent|Permission was refused" /tmp/guest.log' || { echo "FAIL  the message wasn't clear"; exit 1; }
    echo "PASS  refused with a clear message"
fi
vm "sudo tee /etc/polkit-1/rules.d/10-l2w.rules >/dev/null" <<'RULE'
polkit.addRule(function(a, s) { if ((a.id == "org.freedesktop.udisks2.open-device" || a.id == "org.freedesktop.udisks2.loop-setup") && s.user == "tech" && s.active) return polkit.Result.YES; });
RULE
vm 'sudo systemctl restart polkit; sleep 2'
echo "== guest.py"
rc=0
if [ "$kind" = flatpak ]; then
    vm 'ls -ld /run/media 2>&1 || true'
    seat "$cli write /home/tech/img/linux.iso --drive $dev --yes-erase-this-drive" || rc=1
    # Nothing has been mounted since this PC started, so the sandbox may need one restart.
    seat "$cli info /home/tech/img/windows.iso" || { vm 'sudo grep -q "open it again" /tmp/guest.log' && echo "PASS  asked for one restart"; } || rc=1
    seat "$cli write /home/tech/img/windows.iso --drive $dev --yes-erase-this-drive" || rc=1
    vm 'sudo grep -q "every hash in the 2 install.swm parts" /tmp/guest.log' || rc=1
else
    seat "$py -I /home/tech/guest.py /home/tech/img" || rc=1
fi
vm 'sudo ausearch -m avc -ts recent 2>/dev/null | grep -i -E "udisks|lin2win" | tail -5; sudo journalctl -b -u udisks2 --no-pager | tail -8; sudo poweroff' || true
for _ in $(seq 1 30); do kill -0 "$(cat "$w/pid")" 2>/dev/null || break; sleep 1; done
[ "$rc" = 0 ] || { echo "guest tests failed on $name"; exit 1; }

echo "== booting a UEFI PC from the stick"
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$w/vars.fd"
timeout 180 qemu-system-x86_64 "${accel[@]}" -machine q35 -m 1024 -display none -no-reboot -net none \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive "if=pflash,format=raw,file=$w/vars.fd" -device qemu-xhci \
    -drive "id=s1,if=none,format=raw,file=$w/stick.img" -device usb-storage,drive=s1,removable=on \
    -serial "file:$w/boot.log" || true
if grep -a "L2W-BOOT-OK windows" "$w/boot.log"; then echo "PASS  $name: the stick boots"; else
    echo "FAIL  the stick didn't boot"; tail -c 1500 "$w/boot.log"; exit 1; fi
