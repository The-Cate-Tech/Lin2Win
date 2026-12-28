#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Install the newest Lin2Win release the easy way (decision D14):
#   curl -fsSL https://raw.githubusercontent.com/The-Cate-Tech/Lin2Win/main/scripts/install.sh | bash
#
# On Rocky, RHEL, Alma, Fedora and openSUSE it installs the .rpm; on Debian, Ubuntu, Mint and Pop!_OS
# the .deb (your password is asked for, by sudo). Anywhere else, or with --user, it unpacks the
# portable tarball into your home folder with a menu entry: no root at all.
# Every download is checked against the release's SHA256SUMS before anything is installed.
#
#   bash install.sh             native package where there is one, else the --user install
#   bash install.sh --user      home-folder install only, never sudo
#   bash install.sh --uninstall remove the home-folder install (packages: your package manager)
set -euo pipefail

REPO="The-Cate-Tech/Lin2Win"
BASE="https://github.com/$REPO/releases/latest/download"
DEST="$HOME/.local/opt/lin2win"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"
mode="auto"

say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31mlin2win install:\033[0m %s\n' "$*" >&2; exit 1; }

case "${1:-}" in
    --user) mode="user" ;;
    --uninstall) mode="uninstall" ;;
    -h|--help) sed -n '3,15p' "$0" 2>/dev/null || true; exit 0 ;;
    "") ;;
    *) die "unknown option $1 (try --help)" ;;
esac

if [ "$mode" = "uninstall" ]; then
    rm -rf "$DEST"
    rm -f "$HOME/.local/bin/lin2win" "$APPS/lin2win.desktop" "$ICONS/lin2win.png"
    update-desktop-database "$APPS" >/dev/null 2>&1 || true
    say "Removed the home-folder install."
    if command -v rpm >/dev/null && rpm -q --whatprovides lin2win >/dev/null 2>&1; then
        echo "The system package is still installed. Remove it with your package manager (sudo dnf remove phosphor-lin2win)."
    elif command -v dpkg >/dev/null && dpkg -s lin2win >/dev/null 2>&1; then
        echo "The system package is still installed. Remove it with:  sudo apt remove lin2win"
    fi
    exit 0
fi

[ "$(uname -m)" = "x86_64" ] || die "Lin2Win builds are for 64-bit Intel/AMD (x86_64) only, for now."
for t in curl sha256sum tar; do command -v "$t" >/dev/null || die "$t is needed"; done
tmp="$(mktemp -d -t lin2win-install.XXXXXX)"
trap 'rm -rf "$tmp"' EXIT

fetch() {  # fetch FILE: download it from the latest release and check it against SHA256SUMS
    [ -f "$tmp/SHA256SUMS" ] || curl -fsSL --retry 3 -o "$tmp/SHA256SUMS" "$BASE/SHA256SUMS"
    say "Downloading $1"
    curl -fL --retry 3 --progress-bar -o "$tmp/$1" "$BASE/$1"
    grep -E "^[0-9a-f]{64}  $1\$" "$tmp/SHA256SUMS" > "$tmp/one.sum" || die "$1 isn't listed in SHA256SUMS"
    (cd "$tmp" && sha256sum --quiet -c one.sum) || die "$1 failed its SHA-256 check; nothing was installed"
}

native=""
if [ "$mode" = "auto" ]; then
    if command -v dnf >/dev/null; then native="dnf"
    elif command -v zypper >/dev/null; then native="zypper"
    elif command -v apt-get >/dev/null; then native="apt"
    fi
fi

case "$native" in
    dnf)
        fetch lin2win-x86_64.rpm
        sudo dnf install -y "$tmp/lin2win-x86_64.rpm" ;;
    zypper)
        fetch lin2win-x86_64.rpm
        sudo zypper --non-interactive install --allow-unsigned-rpm "$tmp/lin2win-x86_64.rpm" ;;
    apt)
        fetch lin2win_amd64.deb
        chmod 644 "$tmp/lin2win_amd64.deb"
        chmod 755 "$tmp"
        sudo apt-get install -y "$tmp/lin2win_amd64.deb" ;;
    *)
        fetch lin2win-x86_64.tar.gz
        rm -rf "$DEST"
        mkdir -p "$(dirname "$DEST")" "$HOME/.local/bin" "$APPS" "$ICONS"
        tar xzf "$tmp/lin2win-x86_64.tar.gz" -C "$(dirname "$DEST")"
        ln -sf "$DEST/lin2win" "$HOME/.local/bin/lin2win"
        sed "s|^Exec=.*|Exec=$DEST/lin2win|" "$DEST/lin2win.desktop" | grep -v '^X-AppImage' > "$APPS/lin2win.desktop"
        cp "$DEST/lin2win.png" "$ICONS/lin2win.png"
        update-desktop-database "$APPS" >/dev/null 2>&1 || true
        gtk-update-icon-cache -f -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" >/dev/null 2>&1 || true
        case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "Note: add ~/.local/bin to your PATH to run lin2win from a terminal." ;; esac ;;
esac

if ! command -v udisksctl >/dev/null && ! [ -e /usr/libexec/udisks2/udisksd ] && ! [ -e /usr/lib/udisks2/udisksd ]; then
    echo "Note: udisks2 doesn't seem to be installed, and Lin2Win needs it (sudo pacman -S udisks2 on Arch)."
fi
if ! command -v mkfs.vfat >/dev/null && ! [ -e /usr/sbin/mkfs.vfat ] && ! [ -e /sbin/mkfs.vfat ]; then
    echo "Note: dosfstools isn't installed, and Windows USBs need it (sudo pacman -S dosfstools on Arch)."
fi
say "Phosphor Lin2Win is installed. Open it from your app menu, or run:  lin2win"
echo "Try it without a USB stick first:  lin2win --test-mode"
