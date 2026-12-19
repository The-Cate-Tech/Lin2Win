#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Installs Lin2Win for the current user, from this source folder. No root.
#   bash scripts/dev-install.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
share="${XDG_DATA_HOME:-$HOME/.local/share}"
venv="$share/lin2win/venv"
bin="$HOME/.local/bin"

need() {
    if command -v dnf >/dev/null; then echo "sudo dnf install $1"
    elif command -v apt-get >/dev/null; then echo "sudo apt install $2"
    elif command -v pacman >/dev/null; then echo "sudo pacman -S $3"
    else echo "install $1 with your package manager"; fi
}

command -v python3 >/dev/null || { echo "python3 is missing. Install it with:  $(need python3 python3 python)" >&2; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Python 3.11 or newer is needed" >&2; exit 1; }
python3 -c 'import venv, ensurepip' 2>/dev/null || {
    echo "Python's venv module is missing. Install it with:  $(need python3 python3-venv python)" >&2; exit 1; }
if ! command -v udisksctl >/dev/null; then
    echo "Note: udisks2 seems to be missing; Lin2Win needs it. Install it with:  $(need udisks2 udisks2 udisks2)" >&2
fi

python3 -m venv "$venv"
"$venv/bin/pip" install --quiet --upgrade pip
"$venv/bin/pip" install --quiet --upgrade "$here"

mkdir -p "$bin"
ln -sf "$venv/bin/lin2win" "$bin/lin2win"

mkdir -p "$share/icons/hicolor/scalable/apps" "$share/icons/hicolor/256x256/apps" \
         "$share/icons/hicolor/48x48/apps" "$share/applications"
cp "$here/data/lin2win.svg" "$share/icons/hicolor/scalable/apps/lin2win.svg"
cp "$here/data/lin2win-256.png" "$share/icons/hicolor/256x256/apps/lin2win.png"
cp "$here/data/lin2win-48.png" "$share/icons/hicolor/48x48/apps/lin2win.png"
sed "s|^Exec=.*|Exec=$bin/lin2win|" "$here/data/lin2win.desktop" > "$share/applications/lin2win.desktop"

gtk-update-icon-cache -f -t "$share/icons/hicolor" >/dev/null 2>&1 || true
update-desktop-database "$share/applications" >/dev/null 2>&1 || true

echo "Installed. Open Lin2Win from the app grid, or run:  lin2win"
echo "Practice run with pretend drives:  lin2win --test-mode"
if ! command -v wimlib-imagex >/dev/null; then
    if command -v dnf >/dev/null && ! grep -qi fedora /etc/os-release 2>/dev/null; then
        echo "For Windows ISOs with an install.wim over 4 GiB, run once:  bash scripts/setup-wimlib-distrobox.sh"
    else
        echo "For Windows ISOs with an install.wim over 4 GiB, install wimlib:  $(need wimlib-utils wimtools wimlib)"
    fi
fi
