#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Make the VM tests' two images (D18). Neither holds anything of Microsoft's: windows.iso has a
# Windows installer's layout, a real WIM over 4 GiB, and GRUB in place of Microsoft's boot file,
# set to print a marker. linux.iso is a real hybrid ISO from grub-mkrescue, with its own marker.
#   tests/vm/images.sh OUTPUT_FOLDER WIMLIB_IMAGEX
# Needs: genisoimage, xorriso, mtools, grub-common, grub-efi-amd64-bin.
set -euo pipefail
out="$(mkdir -p "$1" && cd "$1" && pwd)"
wim="$2"
w="$out/work"
rm -rf "$w"
mkdir -p "$w/win/sources" "$w/win/efi/boot" "$w/win/efi/microsoft/boot" "$w/win/boot" \
         "$w/win/support/logging" "$w/payload" "$w/small" "$w/live/boot/grub"

marker() {
    printf 'serial --unit=0 --speed=115200\nterminal_output serial console\n'
    printf 'insmod part_gpt\ninsmod fat\n'
    if [ "$1" = win ]; then
        printf 'search --no-floppy --file /sources/install.swm --set=root\n'
        printf 'if [ -f /sources/install2.swm -a -f /sources/boot.wim ]; then echo "L2W-BOOT-OK windows"; fi\n'
    else
        printf 'echo "L2W-BOOT-OK linux"\n'
    fi
    printf 'sleep 3\nhalt\n'
}
marker win > "$w/win.cfg"
marker linux > "$w/live/boot/grub/grub.cfg"
grub-mkstandalone -O x86_64-efi -o "$w/win/efi/boot/bootx64.efi" \
    --modules="part_gpt fat search search_fs_file serial echo test halt sleep" "boot/grub/grub.cfg=$w/win.cfg"
head -c 40000000 /dev/urandom > "$w/live/filler"
grub-mkrescue -o "$out/linux.iso" "$w/live" >/dev/null 2>&1

# Four files, because wimlib never splits inside one: like Windows, no single one is over 4 GiB.
for i in 1 2 3 4; do
    openssl enc -aes-128-ctr -pass "pass:$i" -nosalt -in /dev/zero 2>/dev/null | head -c 1150000000 > "$w/payload/$i.bin" || true
done
"$wim" capture "$w/payload" "$w/win/sources/install.wim" "Windows Test Home" --compress=none >/dev/null
rm -rf "$w/payload"
head -c 3000000 /dev/urandom > "$w/small/a"
"$wim" capture "$w/small" "$w/win/sources/boot.wim" "Setup" >/dev/null
for f in setup.exe bootmgr bootmgr.efi autorun.inf boot/bcd boot/boot.sdi efi/microsoft/boot/bcd \
         sources/setup.exe "support/logging/A Long Name With Spaces and ü.xsd"; do
    head -c 70000 /dev/urandom > "$w/win/$f"
done
: > "$w/win/sources/empty.txt"
genisoimage -quiet -udf -allow-limited-size -input-charset utf-8 -iso-level 3 -J -joliet-long -D -N \
    -relaxed-filenames -V L2W_TEST_X64 -o "$out/windows.iso" "$w/win"
rm -rf "$w"
ls -la "$out"
