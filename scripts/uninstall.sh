#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Removes what dev-install.sh put in place. Leaves the lin2win-wimlib container, if any:
#   distrobox rm lin2win-wimlib
set -euo pipefail
share="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$share/lin2win"
rm -f "$HOME/.local/bin/lin2win" "$share/applications/lin2win.desktop" \
      "$share/icons/hicolor/scalable/apps/lin2win.svg" \
      "$share/icons/hicolor/256x256/apps/lin2win.png" \
      "$share/icons/hicolor/48x48/apps/lin2win.png"
gtk-update-icon-cache -f -t "$share/icons/hicolor" >/dev/null 2>&1 || true
update-desktop-database "$share/applications" >/dev/null 2>&1 || true
echo "Removed."
